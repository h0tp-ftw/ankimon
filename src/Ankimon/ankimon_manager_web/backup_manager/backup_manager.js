/**
 * Backup Manager: the backups, the save being played beside them, and the
 * prompts that create, restore or delete one.
 *
 * Python's side is BackupBridge in ankimon_items_web/shop_obj.py. Slow calls
 * answer later through the window.onBackup… functions. Restoring only prepares a
 * backup: it replaces the current save at the next full Anki restart.
 */

(function () {
	'use strict';

	const CANCEL_IMPORT = 'Ankimon → Saves & Backups → Cancel Pending Save Import';
	// What to know while a restore, or another save import, is on its way.
	const PENDING = {
		pending: ['Restart Anki to load the save you prepared.', `You keep playing your current save until then. To cancel, use ${CANCEL_IMPORT}.`],
		installed: ['This save import has already installed.', `Only its record is left. To clear it, use ${CANCEL_IMPORT}.`],
		unknown: ['Ankimon can’t tell if a save import has installed.', `Use ${CANCEL_IMPORT} before you restore a backup.`],
		cancelled: ['This save import was cancelled.', 'It will not install.'],
	};

	let backupBridge;
	let modalAction = null;
	let modalOpener = null;
	let restoreResultHandler = null;
	let createResultHandler = null;
	let contextToken = null;
	let actionInProgress = false;
	let bridgeActionBusy = false;
	let interruptedButton = null;
	let listRequest = 0;
	let refreshTimer = null;
	let renderedSnapshot = null;
	let currentSave = null;
	let retention = null;
	let pendingImport = null;
	let cursorRow = null;
	let cursorOnNewest = false;
	let explained = null;
	const shown = new Map(); // Each row, and the backup it shows.
	const pageId = `${Date.now()}-${Math.random()}`;
	const number = new Intl.NumberFormat().format;
	const byId = (id) => document.getElementById(id);

	window.onBackupsLoaded = (data) => {
		if (!data || data.request_id !== `${pageId}:${listRequest}` || data.pending === true) return;
		if (data.retry || data.stale) {
			clearTimeout(refreshTimer);
			refreshTimer = setTimeout(refresh, 150);
			return;
		}
		render(data);
	};

	window.onBackupRestored = (result) => {
		if (restoreResultHandler) restoreResultHandler(result);
	};

	window.onBackupCreated = (result) => {
		if (createResultHandler) createResultHandler(result);
	};

	function node(tag, className, parent, text) {
		const element = document.createElement(tag);
		element.className = className;
		if (text) element.textContent = text;
		if (parent) parent.append(element);
		return element;
	}

	/** Every fact about a save is a name over its detail. */
	function pair(className, name, detail) {
		const cell = node('span', `save-pair ${className}`);
		node('strong', '', cell, name);
		if (detail) node('span', '', cell, detail);
		return cell;
	}

	/** The lead Pokémon, the trainer and the collection in a save. */
	function factsOf(save) {
		const lead = node('div', 'backup-lead');
		if (save.sprite) {
			const sprite = node('img', 'save-sprite', lead);
			sprite.alt = '';
			sprite.onerror = () => sprite.remove();
			sprite.src = `../${save.sprite}`;
		}
		if (save.unreadable || (save.pokemon_count === undefined && !save.trainer_name)) {
			lead.append(save.unreadable
				? pair('', 'Unreadable save', 'It may be damaged')
				: pair('', 'No details', 'Made by an older Ankimon'));
			return [lead];
		}
		const known = (value) => value && value !== 'N/A';
		lead.append(known(save.main_pokemon_name)
			? pair('', save.main_pokemon_name, `Lv. ${save.main_pokemon_level}`)
			: pair('', 'No lead Pokémon'));
		return [
			lead,
			pair('backup-trainer', known(save.trainer_name) ? save.trainer_name : 'Unknown trainer', `$${number(save.trainer_cash || 0)}`),
			pair('backup-collection', `${number(save.pokemon_count || 0)} Pokémon`, `${number(save.item_count || 0)} ${save.item_count === 1 ? 'item' : 'items'}`),
		];
	}

	/** When a backup was made. `sameMinute` adds seconds to tell two apart. */
	function timeOf(backup, sameMinute) {
		const [, year, month, day, ...clock] = (/^(\d{4})-(\d\d)-(\d\d) (\d\d)-(\d\d)-(\d\d)/.exec(backup.date) || []).map(Number);
		if (!year) return { day: backup.date || 'Unknown date', time: '', full: backup.date || 'an unknown date' };
		const made = new Date(year, month - 1, day, ...clock);
		const today = new Date();
		const days = Math.round((today.setHours(0, 0, 0, 0) - new Date(year, month - 1, day)) / 86400000);
		return {
			day: { 0: 'Today', 1: 'Yesterday' }[days] || (days > 1 ? `${number(days)} days ago` : 'Later than now'),
			time: made.toLocaleString(undefined, {
				year: year === today.getFullYear() ? undefined : 'numeric',
				month: 'short',
				day: 'numeric',
				hour: 'numeric',
				minute: '2-digit',
				second: sameMinute ? '2-digit' : undefined,
			}),
			full: made.toLocaleString(undefined, { dateStyle: 'full', timeStyle: 'medium' }),
		};
	}

	function render(data) {
		bridgeActionBusy = Boolean(data && data.busy);
		if (data && data.error) {
			renderError(data.error);
			setActionBusy(actionInProgress || bridgeActionBusy);
			return;
		}
		const backups = (data && data.backups) || [];
		contextToken = data.context || null;
		// The day is part of it, or "Today" would outlive midnight.
		const snapshot = JSON.stringify([data.context, backups, data.current, new Date().toDateString()]);
		if (snapshot !== renderedSnapshot) {
			if (modalAction) closeModal();
			renderedSnapshot = snapshot;
			currentSave = data.current || null;
			retention = data.retention || null;
			renderCurrentSave();
			renderBackups(backups);
		}
		renderPendingStatus(data.pending || null);
		setActionBusy(actionInProgress || bridgeActionBusy);
	}

	function renderCurrentSave() {
		byId('current-save').classList.toggle('hidden', !currentSave);
		byId('current-save-facts').replaceChildren(...(currentSave ? factsOf(currentSave) : []));
	}

	function renderBackups(backups) {
		const list = byId('backup-list');
		const oldRows = [...shown.keys()];
		const oldPath = cursorRow && shown.get(cursorRow).path;
		const focused = list.contains(document.activeElement) && document.activeElement.classList[0];
		const minutes = backups.map((backup) => String(backup.date).slice(0, 16));
		shown.clear();
		list.replaceChildren(...backups.map((backup, index) => {
			backup.when = timeOf(backup, minutes.filter((minute) => minute === minutes[index]).length > 1);
			const { day, time, full } = backup.when;
			const row = node('li', 'backup-row px-row');
			row.dataset.help = 'restore';
			node('button', 'backup-date px-name', row).append(pair('', day, time));
			row.append(...factsOf(backup));
			const actions = node('div', 'backup-actions', row);
			node('button', 'restore-btn px-button', actions, 'Restore').ariaLabel = `Restore the backup from ${full}`;
			const remove = node('button', 'delete-btn px-button danger', actions, 'Delete');
			remove.ariaLabel = `Delete the backup from ${full}`;
			remove.dataset.help = 'delete';
			shown.set(row, backup);
			return row;
		}));
		byId('backup-title').textContent = backups.length === 1 ? '1 backup'
			: backups.length ? `${number(backups.length)} backups` : 'No backups yet';

		// The cursor and the focus stay on their backup. If it is gone, they
		// move to the one that took its place.
		const rows = [...shown.keys()];
		const place = Math.min(oldRows.indexOf(cursorRow), rows.length - 1);
		const row = cursorOnNewest ? rows[0] : rows.find((candidate) => shown.get(candidate).path === oldPath) || rows[place];
		cursorOnNewest = false;
		cursorRow = null;
		explained = null;
		selectRow(row || null);
		if (row && focused) row.querySelector(`.${focused}`).focus({ preventScroll: true });
	}

	function renderPendingStatus(pending) {
		// The token names the import, so an older note never marks a new one.
		const source = pending && pending.state === 'pending' && recall('source', pending.token);
		for (const [row, backup] of shown) {
			const prepared = Boolean(source) && backup.path === source;
			if (prepared === row.classList.contains('prepared')) continue;
			row.classList.toggle('prepared', prepared);
			if (prepared) row.querySelector('.backup-actions').prepend(node('span', 'px-badge', null, 'Restart Anki'));
			else row.querySelector('.px-badge').remove();
		}
		if (!pending && !pendingImport) return;
		pendingImport = pending;
		explained = null;
		if (!pending) {
			explain(cursorRow ? 'restore' : 'rest');
			return;
		}
		const [title, detail] = PENDING[pending.state] || PENDING.unknown;
		say('timer-ball', title, pending.error ? `${detail} Details: ${pending.error}` : detail, pending.warning || recall('warning', pending.token));
	}

	/** Notes about a prepared restore, kept while its import is pending. */
	function remember(kind, token, value) {
		if (!token || !value) return;
		try {
			localStorage.setItem(`ankimon-backup-${kind}-${token}`, value);
		} catch (error) {
			console.warn(`Could not save the restore ${kind} for later.`, error);
		}
	}

	function recall(kind, token) {
		try {
			return localStorage.getItem(`ankimon-backup-${kind}-${token}`) || '';
		} catch (error) {
			console.warn(`Could not read the saved restore ${kind}.`, error);
			return '';
		}
	}

	function renderError(message) {
		if (modalAction) closeModal();
		contextToken = null;
		renderedSnapshot = null;
		cursorRow = null;
		shown.clear();
		byId('backup-title').textContent = 'Backups';
		byId('backup-list').replaceChildren(node('li', 'backup-error', null, message));
	}

	function selectRow(row) {
		if (cursorRow && cursorRow !== row) cursorRow.classList.remove('current');
		cursorRow = row;
		if (row) row.classList.add('current');
		explain(row ? 'restore' : 'rest');
	}

	/** Fill the dialogue box with what happens to the player, then the details. */
	function say(icon, ...lines) {
		const image = byId('backup-status').querySelector('img');
		image.onerror = () => image.classList.add('hidden');
		image.classList.remove('hidden');
		image.src = `../../user_files/sprites/items/${icon}.png`;
		byId('backup-status-text').replaceChildren(...lines.filter(Boolean).map((line) => node('p', '', null, line)));
	}

	function explain(topic) {
		// A pending import stays readable until Anki restarts.
		const backup = cursorRow && shown.get(cursorRow);
		const key = `${topic} ${backup && backup.path}`;
		if (pendingImport || key === explained) return;
		explained = key;
		const rule = retention && `Ankimon makes one each time you close Anki. It keeps ${retention.count ? `the newest ${retention.count}` : 'them'} for up to ${retention.days} days.`;
		if (topic === 'restore') {
			const maker = { true: 'by you ', false: 'automatically ' }[backup.manual] || '';
			say('max-revive', 'Go back to this save the next time you restart Anki.', `Made ${maker}on ${backup.when.full}.`);
		} else if (topic === 'delete') {
			say('red-card', 'Delete this backup for good.', 'Your current save stays as it is.');
		} else if (topic === 'create') {
			say('poke-doll', 'Save a copy of your game as it is now.', rule);
		} else if (topic === 'files') {
			say('scope-lens', 'Open the folder with your backups.', retention && `Copy one somewhere else to keep it longer than ${retention.days} days.`);
		} else {
			say('skull-fossil', shown.size ? 'Pick a backup to go back to it.' : 'Make your first backup, or just keep playing.', rule);
		}
	}

	function refresh() {
		if (backupBridge) {
			clearTimeout(refreshTimer);
			const request = `${pageId}:${++listRequest}`;
			backupBridge.getBackups(request, window.onBackupsLoaded);
		} else {
			renderError('Backup Manager is still connecting to Ankimon.');
		}
	}

	function setActionBusy(busy) {
		const buttons = [byId('manual-backup-btn'), byId('open-folder-btn'), ...document.querySelectorAll('.backup-actions button')];
		if (busy && buttons.includes(document.activeElement)) interruptedButton = document.activeElement;
		buttons.forEach((button) => { button.disabled = busy; });
		if (busy || !interruptedButton) return;
		// Disabling a button takes its focus away, so give it back.
		if (document.activeElement === document.body) interruptedButton.focus({ preventScroll: true });
		interruptedButton = null;
	}

	function showToast(message, isError = false) {
		const toast = byId('toast');
		toast.textContent = message;
		toast.classList.toggle('error', isError);
		toast.classList.add('visible');
		clearTimeout(toast._timer);
		toast._timer = setTimeout(() => toast.classList.remove('visible'), 3000);
	}

	/** Make one bridge call at a time and report how it went. */
	function run(call, onSuccess, failure) {
		if (actionInProgress || bridgeActionBusy) {
			showToast('Another backup action is already in progress.', true);
			return;
		}
		actionInProgress = true;
		setActionBusy(true);
		let completed = false;
		const reply = (result) => {
			if (completed || (result && result.pending === true)) return;
			completed = true;
			actionInProgress = false;
			setActionBusy(bridgeActionBusy);
			if (result && result.ok) {
				onSuccess(result);
				return;
			}
			console.error((result && (result.traceback || result.error)) || failure);
			showToast((result && result.error) || failure, true);
		};
		try {
			call(reply);
		} catch (error) {
			reply({ ok: false, error: error.message });
		}
	}

	/** The save that a prompt is about, under a heading. */
	function saveCard(heading, save) {
		const card = node('div', 'save-card');
		node('h3', 'px-heading', card, heading);
		card.append(...factsOf(save));
		return card;
	}

	function backupCard(backup) {
		const { day, time } = backup.when;
		return saveCard(time ? `${day}, ${time}` : day, backup);
	}

	/** The save confirmed in a prompt, or null while the page is still loading. */
	function confirmedContext() {
		if (!contextToken) showToast('Ankimon is still reading your save. Try again in a moment.', true);
		return contextToken;
	}

	function askCreate() {
		const context = confirmedContext();
		if (!context) return;
		const full = retention && retention.count && shown.size >= retention.count;
		ask({
			title: 'Create a new backup?',
			saves: currentSave ? [saveCard('Current save', currentSave)] : [],
			message: `It saves a copy of your game as it is now.${full ? ` Ankimon keeps the newest ${retention.count}, so your oldest backup will be deleted.` : ''}`,
			confirm: 'Create backup',
			action: () => run((reply) => {
				createResultHandler = (result) => {
					reply(result);
					refresh();
				};
				backupBridge.createBackup(context, createResultHandler);
			}, () => {
				cursorOnNewest = true;
				showToast('Backup created.');
			}, 'Could not create the backup.'),
		});
	}

	function askRestore(backup) {
		const context = confirmedContext();
		if (!context) return;
		const saves = [backupCard(backup)];
		if (currentSave) saves.unshift(saveCard('Current save', currentSave), node('span', 'save-arrow'));
		ask({
			title: 'Restore this backup?',
			saves,
			message: 'It replaces your current save the next time you fully restart Anki. Until then, you keep playing your current save.',
			confirm: 'Prepare restore',
			action: () => run((reply) => {
				restoreResultHandler = (result) => {
					reply(result);
					refresh();
				};
				backupBridge.restoreBackup(backup.path, context, restoreResultHandler);
			}, (result) => {
				remember('source', result.pending_token, backup.path);
				remember('warning', result.pending_token, result.warning);
				renderPendingStatus({ state: 'pending', token: result.pending_token, warning: result.warning });
				showToast('Restore prepared. Restart Anki to finish it.');
			}, 'Could not prepare the restore.'),
		});
	}

	function askDelete(backup) {
		ask({
			title: 'Delete this backup?',
			saves: [backupCard(backup)],
			message: 'You can’t undo this. Your current save stays as it is.',
			confirm: 'Delete backup',
			danger: true,
			action: () => run((reply) => {
				backupBridge.deleteBackup(backup.path, (result) => {
					reply(result);
					refresh();
				});
			}, () => showToast('Backup deleted.'), 'Could not delete the backup.'),
		});
	}

	function openFolder() {
		run((reply) => backupBridge.openBackupFolder(reply), () => {}, 'Could not open the backup folder.');
	}

	function ask(prompt) {
		if (!actionInProgress && !bridgeActionBusy && !modalAction) openModal(prompt);
	}

	/** Without an action, the prompt only tells the player something. */
	function openModal({ title, saves = [], message, confirm, danger = false, action = null }) {
		modalOpener = document.activeElement;
		modalAction = action;
		document.querySelector('.app-container').inert = true;
		byId('backup-modal-title').textContent = title;
		byId('backup-modal-saves').replaceChildren(...saves);
		byId('backup-modal-message').textContent = message;
		const confirmButton = byId('backup-modal-confirm');
		confirmButton.textContent = confirm;
		confirmButton.classList.toggle('primary', !danger);
		confirmButton.classList.toggle('danger', danger);
		byId('backup-modal-cancel').classList.toggle('hidden', !action);
		byId('backup-modal').classList.remove('hidden');
		(action ? byId('backup-modal-cancel') : confirmButton).focus();
	}

	function closeModal() {
		modalAction = null;
		document.querySelector('.app-container').inert = false;
		byId('backup-modal').classList.add('hidden');
		if (modalOpener && modalOpener.isConnected) modalOpener.focus({ preventScroll: true });
		modalOpener = null;
	}

	window.showBackupNotice = (message, isError) => {
		closeModal();
		refresh();
		openModal({ title: isError ? 'Save import not cancelled' : 'Save import', message, confirm: 'OK' });
	};

	window.retireBackupConfirmation = () => {
		closeModal();
		contextToken = null;
		++listRequest;
		clearTimeout(refreshTimer);
	};

	/** The control one step away. The arrow keys move like a D-pad: the backups
	 * are in the middle, Create is on their left and View backup files is above. */
	function neighborOf(from, key) {
		const vertical = key === 'ArrowUp' || key === 'ArrowDown';
		const step = key === 'ArrowUp' || key === 'ArrowLeft' ? -1 : 1;
		const rows = [...shown.keys()];
		const stops = (row) => (row ? [...row.querySelectorAll('button:not(:disabled)')] : []);
		const create = byId('manual-backup-btn');
		const files = byId('open-folder-btn');
		const row = from.closest('.backup-row');
		if (row && vertical) {
			const next = rows[rows.indexOf(row) + step];
			return next ? stops(next)[stops(row).indexOf(from)] : step < 0 && files;
		}
		if (row) return stops(row)[stops(row).indexOf(from) + step] || (step < 0 && create);
		if (from === files) return key === 'ArrowLeft' ? create : key === 'ArrowDown' && stops(rows[0])[0];
		if (from === create) return key === 'ArrowRight' && (stops(rows[0])[0] || files);
		return from === document.body && vertical && stops(rows[0])[0];
	}

	function onKeyDown(event) {
		const isArrow = event.key.startsWith('Arrow');
		const modal = byId('backup-modal');
		if (!modal.classList.contains('hidden')) {
			if (event.key === 'Escape') {
				event.preventDefault();
				closeModal();
			} else if (event.key === 'Tab' || isArrow) {
				const buttons = [...modal.querySelectorAll('button:not(.hidden)')];
				const back = event.shiftKey || event.key === 'ArrowLeft' || event.key === 'ArrowUp';
				const index = buttons.indexOf(document.activeElement) + (back ? -1 : 1);
				event.preventDefault();
				buttons[(index + buttons.length) % buttons.length].focus();
			}
			return;
		}
		if (!isArrow || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey
			|| !byId('nav-menu').classList.contains('hidden')) return;
		const next = neighborOf(document.activeElement, event.key);
		if (!next) return;
		event.preventDefault();
		next.focus({ preventScroll: true });
		next.scrollIntoView({ block: 'nearest' });
	}

	/** Move the cursor to the row under the mouse or the focus and explain the
	 * control there. */
	function point(target) {
		const row = target.closest('.backup-row');
		if (row) selectRow(row);
		const control = target.closest('[data-help]');
		explain(control ? control.dataset.help : cursorRow ? 'restore' : 'rest');
	}

	window.initializeBackupManager = render;
	window.refreshBackups = refresh;
	document.addEventListener('DOMContentLoaded', () => {
		const app = document.querySelector('.app-container');
		app.addEventListener('pointermove', (event) => {
			if (event.pointerType === 'mouse' && !event.buttons) point(event.target);
		});
		app.addEventListener('focusin', (event) => {
			// The cursor belongs to the list. It leaves with the keyboard.
			if (!event.target.closest('#backup-list')) selectRow(null);
			point(event.target);
		});
		// A click anywhere on a row restores it, except on Delete.
		byId('backup-list').addEventListener('click', (event) => {
			const backup = shown.get(event.target.closest('.backup-row'));
			if (!backup) return;
			if (event.target.closest('.delete-btn')) askDelete(backup);
			else askRestore(backup);
		});
		byId('manual-backup-btn').addEventListener('click', askCreate);
		byId('open-folder-btn').addEventListener('click', openFolder);
		byId('backup-modal-cancel').addEventListener('click', closeModal);
		byId('backup-modal-confirm').addEventListener('click', () => {
			const action = modalAction;
			closeModal();
			if (action) action();
		});
		byId('backup-modal').addEventListener('click', (event) => {
			if (event.target.id === 'backup-modal') closeModal();
		});
		document.addEventListener('keydown', onKeyDown);
		new QWebChannel(qt.webChannelTransport, (channel) => {
			backupBridge = channel.objects.backup;
			window.wireNavSwitcher(channel.objects.nav);
			refresh();
		});
	});
	window.addEventListener('pagehide', window.retireBackupConfirmation);
	window.addEventListener('focus', refresh);
	window.addEventListener('pageshow', refresh);
	document.addEventListener('visibilitychange', () => {
		if (document.hidden) window.retireBackupConfirmation();
		else refresh();
	});
})();
