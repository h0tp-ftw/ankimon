// A class, a label and what happened, as {us} and {them}.
const OUTCOME_META = Object.freeze({
    caught: ['badge-caught', 'Caught', 'You caught the wild {them} with {us}.'],
    defeated: ['badge-defeated', 'Defeated', '{us} defeated the wild {them}.'],
    lost: ['badge-lost', 'Lost', '{us} fainted, so the wild {them} won.'],
    escaped: ['badge-escaped', 'Escaped', 'The wild {them} got away from {us}.'],
});

let mobileBridge = null;
let nav = null;

new QWebChannel(qt.webChannelTransport, function(channel) {
    mobileBridge = channel.objects.mobile;
    nav = channel.objects && channel.objects.nav;
    window.nav = nav;
    loadHistory();
    if (window.wireNavSwitcher) {
        window.wireNavSwitcher(nav);
    }
});

function goToMobileReviews() {
    if (nav && typeof nav.openMobile === 'function') {
        nav.openMobile();
    }
}

function goToHistory() {
    // Already on History tab
}

function loadHistory() {
    if (!mobileBridge || typeof mobileBridge.getMobileHistory !== 'function') return;
    mobileBridge.getMobileHistory(function(historyList) {
        initializeHistory(historyList);
    });
}

window.initializeHistory = function(historyList) {
    renderHistory(historyList);
    describeHistory(historyList);
};

window.liveRefreshHistory = window.initializeHistory;

function describeHistory(historyList) {
    const count = Array.isArray(historyList) ? historyList.length : 0;
    document.getElementById('clear-history').disabled = count === 0;
    if (count === 0) {
        Menu.say('Battles from your mobile and web reviews are listed here.', 'Resolve some reviews to start the list.', 'timer-ball');
    } else {
        Menu.say(`${count === 1 ? 'This battle is' : `These ${count} battles are`} finished.`,
            'Every reward here is already in your game.', 'timer-ball');
    }
}

function finiteNumber(value, fallback) {
    if (typeof value !== 'number' && typeof value !== 'string') return fallback;
    if (typeof value === 'string' && value.trim() === '') return fallback;
    const number = Number(value);
    return Number.isFinite(number) ? number : fallback;
}

function positiveNumber(value) {
    const number = finiteNumber(value, 0);
    return number > 0 ? number : 0;
}

function makeElement(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = String(text);
    return element;
}

function appendText(element, text) {
    element.appendChild(document.createTextNode(String(text)));
}

function renderHistory(historyList) {
    const emptyEl = document.getElementById('history-empty');
    const listEl = document.getElementById('history-list');

    const entries = Array.isArray(historyList) ? historyList : [];
    if (entries.length === 0) {
        if (emptyEl) emptyEl.classList.remove('hidden');
        if (listEl) listEl.classList.add('hidden');
        return;
    }
    
    if (emptyEl) emptyEl.classList.add('hidden');
    if (listEl) listEl.classList.remove('hidden');
    
    listEl.replaceChildren();

    entries.forEach(entry => {
        if (!entry || typeof entry !== 'object') return;

        const outcome = Object.prototype.hasOwnProperty.call(OUTCOME_META, entry.outcome)
            ? String(entry.outcome)
            : '';
        const outcomeMeta = outcome ? OUTCOME_META[outcome] : null;
        const companion = (entry.companion_shiny ? '✨ ' : '') + (entry.companion_name || 'Companion');
        const enemy = (entry.enemy_shiny ? '✨ ' : '') + (entry.enemy_name || '???');
        const item = makeElement('div', 'history-item px-row' + (outcome ? ` outcome-${outcome}` : ''));
        const [, , story] = outcomeMeta || ['', '', '{us} met a wild {them}.'];
        item.dataset.help = [
            // One pass, so a name that contains a placeholder is left alone.
            story.replace(/\{us\}|\{them\}/g, name => (name === '{us}' ? companion : enemy)).replaceAll('|', '/'),
            formatDate(entry.timestamp),
        ].join('|');

        item.appendChild(makeElement(
            'span', `outcome-badge ${outcomeMeta ? outcomeMeta[0] : ''}`.trim(), outcomeMeta ? outcomeMeta[1] : '–'
        ));

        const details = makeElement('span', 'history-item-details px-name');
        details.tabIndex = -1;
        details.appendChild(makeElement('strong', '', companion));
        details.appendChild(makeElement('small', '', ` Lv.${finiteNumber(entry.companion_level, 5)}`));
        appendText(details, ' vs. ');
        details.appendChild(makeElement('strong', '', enemy));
        details.appendChild(makeElement('small', '', ` Lv.${finiteNumber(entry.enemy_level, 5)}`));
        item.appendChild(details);

        const rewardValues = [
            [entry.xp_gained, 'reward-xp', ' XP'],
            [entry.trainer_xp_gained, 'reward-txp', ' Trainer XP'],
            [entry.cash_gained, 'reward-cash', '¥'],
        ];
        const rewards = makeElement('div', 'history-item-rewards');
        rewardValues.forEach(([rawValue, rewardClass, suffix]) => {
            const value = positiveNumber(rawValue);
            if (!value) return;
            if (rewards.childNodes.length) appendText(rewards, ' ');
            rewards.appendChild(makeElement(
                'span',
                `reward-val ${rewardClass}`,
                `+${value.toLocaleString()}${suffix}`
            ));
        });
        if (!rewards.childNodes.length) appendText(rewards, 'No rewards');
        item.appendChild(rewards);
        item.appendChild(makeElement('span', 'history-item-time', formatTime(entry.timestamp)));

        listEl.appendChild(item);
    });
}

function clearHistory() {
    if (!mobileBridge || typeof mobileBridge.clearMobileHistory !== 'function') return;
    Menu.confirm({
        title: 'Clear battle history?',
        text: 'This empties the list. You keep every reward and every Pokémon.',
        note: 'You won’t be able to undo a battle that is in this list.',
        action: 'Clear History',
        onConfirm() {
            mobileBridge.clearMobileHistory(function(success) {
                if (success) {
                    loadHistory();
                } else {
                    Menu.alert('History not cleared', 'Nothing was removed. If mobile rewards are paused, sync first and try again.');
                }
            });
        },
    });
}

function formatDate(timestamp) {
    const date = new Date(Number(timestamp));
    if (!(Number(timestamp) > 0) || isNaN(date)) return '';
    return date.toLocaleString(undefined, { dateStyle: 'long', timeStyle: 'short' });
}

function formatTime(timestamp) {
    if (!timestamp) return '';
    try {
        // Timestamps arrive as epoch-ms numbers (or numeric strings after a
        // JSON round-trip); coerce and guard so an invalid value renders as
        // blank instead of "Invalid Date" — matches formatTime in mobile.js.
        const ts = Number(timestamp);
        if (isNaN(ts) || ts <= 0) return '';
        const date = new Date(ts);
        const now = new Date();
        
        const diffMs = now - date;
        const diffMins = Math.floor(diffMs / (1000 * 60));
        const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
        
        if (diffMins < 1) return 'Just now';
        if (diffMins < 60) return `${diffMins}m ago`;
        if (diffHours < 24) return `${diffHours}h ago`;
        
        return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    } catch (e) {
        return '';
    }
}
