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

function renderHistory(historyList) {
    const emptyEl = document.getElementById('history-empty');
    const listEl = document.getElementById('history-list');
    const tableEl = document.getElementById('history-table');

    const entries = Array.isArray(historyList) ? historyList : [];
    if (entries.length === 0) {
        if (emptyEl) emptyEl.classList.remove('hidden');
        if (tableEl) tableEl.classList.add('hidden');
        return;
    }
    
    if (emptyEl) emptyEl.classList.add('hidden');
    if (tableEl) tableEl.classList.remove('hidden');
    
    listEl.replaceChildren();

    entries.forEach(entry => {
        if (!entry || typeof entry !== 'object') return;

        const outcome = Object.prototype.hasOwnProperty.call(OUTCOME_META, entry.outcome)
            ? String(entry.outcome)
            : '';
        const outcomeMeta = outcome ? OUTCOME_META[outcome] : null;
        const companion = (entry.companion_shiny ? '✨ ' : '') + (entry.companion_name || 'Companion');
        const enemy = (entry.enemy_shiny ? '✨ ' : '') + (entry.enemy_name || '???');
        const companionLevel = finiteNumber(entry.companion_level, 5);
        const enemyLevel = finiteNumber(entry.enemy_level, 5);
        const [, , story] = outcomeMeta || ['', '', '{us} met a wild {them}.'];
        // One pass, so a name that contains a placeholder is left alone.
        const sentence = story.replace(/\{us\}|\{them\}/g, name => (name === '{us}'
            ? `${companion} (Lv.${companionLevel})` : `${enemy} (Lv.${enemyLevel})`));
        const rewards = [[entry.xp_gained, ' XP'], [entry.trainer_xp_gained, ' Trainer XP'], [entry.cash_gained, '¥']]
            .map(([rawValue, unit]) => [positiveNumber(rawValue), unit]);
        const earned = rewards.filter(([value]) => value).map(([value, unit]) => `+${value.toLocaleString()}${unit}`).join(', ');
        const detail = `${earned || 'No rewards'}. ${formatDate(entry.timestamp)}`;

        const item = makeElement('tr', 'history-item px-row' + (outcome ? ` outcome-${outcome}` : ''));
        item.dataset.help = [sentence, detail].map(text => text.replaceAll('|', '/')).join('|');
        const cell = (className, text) => item.appendChild(makeElement('td', className, text));

        const badge = makeElement(
            'span', `outcome-badge ${outcomeMeta ? outcomeMeta[0] : ''} px-name`, outcomeMeta ? outcomeMeta[1] : '–'
        );
        badge.tabIndex = -1;
        badge.role = 'group';
        badge.ariaLabel = `${sentence} ${detail}`;
        cell('', undefined).appendChild(badge);
        cell('name', companion);
        cell('number level', companionLevel);
        cell('name', enemy);
        cell('number level', enemyLevel);
        rewards.forEach(([value, unit], i) => {
            const amount = `+${value.toLocaleString()}${unit === '¥' ? unit : ''}`;
            cell(`number${i === 1 ? ' trainer-xp' : ''}${value ? '' : ' none'}`, value ? amount : '–');
        });
        const [day, time] = formatTime(entry.timestamp);
        cell('number date', day).appendChild(makeElement('span', 'time', time));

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

// The same short form in every row, so that the column can be read down.
function formatTime(timestamp) {
    const date = new Date(Number(timestamp));
    if (!(Number(timestamp) > 0) || isNaN(date)) return ['', ''];
    return [
        date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }),
        date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }),
    ];
}
