// Mobile & Web Reviews: "empty" | "pending" | "replay".
// The cursor, the dialogue box and pop-ups are in menu.js.

// Escape HTML metacharacters before interpolating user-controlled strings
// (Pokemon nicknames) into innerHTML — prevents stored-XSS from malicious names.
function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
}

// --- Battle-text localization -------------------------------------------------
// The desktop battle already routes its narration through the Python Translator;
// this mobile view is a separate hand-rolled path, so it carries its own small
// string table. Placeholders: {enemy} {companion} {move} {xp} are substituted by
// the caller (names arrive pre-wrapped in <strong>). Only the languages we
// localize battle text for are listed; everything else falls back to English.
window.__ankimonLang = 'en';

const MOBILE_I18N = {
    en: {
        wild_appeared: 'Wild {enemy} appeared!',
        companion_lost: '{companion} fainted! Wild {enemy} won the battle.',
        enemy_vulnerable: 'Wild {enemy} is vulnerable! What will you do?',
        companion_used: '{companion} used {move}!',
        enemy_used: 'Wild {enemy} used {move}!',
        companion_recharging: '{companion} is recharging!',
        enemy_recharging: 'Wild {enemy} is recharging!',
        caught: 'You caught {enemy}!',
        defeated: '{enemy} was defeated! {xp}',
        btn_catch: 'Catch',
        btn_defeat: 'Defeat',
        btn_continue: 'Continue',
        btn_next_battle: 'Next Battle',
        btn_finish: 'Finish',
        searching: 'Looking for a wild Pokémon…',
        rare_near: 'Something rare is close…!',
        choice_help: 'Catch it, or defeat it for {xp} XP.',
        saved: 'Saved to your game.',
        unfinished: 'Wild {enemy} is still standing, but you’re out of reviews!',
        unfinished_help: 'Your reviews stay in the queue. Review more on your phone or AnkiWeb, then sync.',
        unfinished_switch: 'Your reviews stay in the queue. Review more on your phone, or choose another attacker.',
        lost_help: 'Continue ends the battle and uses up its reviews.',
        lost_switch: 'Another attacker can still try. Continue ends the battle and uses up its reviews.',
    },
    jp: {
        wild_appeared: '野生の{enemy}が現れた！',
        companion_lost: '{companion}は倒れた！野生の{enemy}に敗れてしまった…',
        enemy_vulnerable: '野生の{enemy}は目を回している！どうする？',
        companion_used: '{companion}の{move}！',
        enemy_used: '野生の{enemy}の{move}！',
        companion_recharging: '{companion}は反動で動けない！',
        enemy_recharging: '野生の{enemy}は反動で動けない！',
        caught: 'やった！{enemy}を捕まえた！',
        defeated: '野生の{enemy}を倒した！ {xp}',
        btn_catch: '捕まえる',
        btn_defeat: 'たおす',
        btn_continue: 'つづける',
        btn_next_battle: 'つぎのバトル',
        btn_finish: '完了',
        searching: '野生のポケモンをさがしています…',
        rare_near: '珍しいポケモンの気配がする…！',
        choice_help: '捕まえるか、たおして経験値{xp}を手に入れよう。',
        saved: 'ゲームに保存しました。',
        unfinished: '野生の{enemy}はまだ倒れていない！でも復習カードが足りない…',
        unfinished_help: '復習はそのまま残ります。スマホやAnkiWebで復習してから同期しよう。',
        unfinished_switch: '復習はそのまま残ります。スマホでもっと復習するか、別のポケモンを選ぼう。',
        lost_help: '「つづける」でバトルが終わり、復習カードを使います。',
        lost_switch: '別のポケモンで再挑戦できます。「つづける」で復習を使って終わります。',
    },
    sp: {
        wild_appeared: '¡Un {enemy} salvaje apareció!',
        companion_lost: '¡{companion} se debilitó! El {enemy} salvaje ganó el combate.',
        enemy_vulnerable: '¡El {enemy} salvaje está vulnerable! ¿Qué quieres hacer?',
        companion_used: '¡{companion} usó {move}!',
        enemy_used: '¡El {enemy} salvaje usó {move}!',
        companion_recharging: '¡{companion} está recargando!',
        enemy_recharging: '¡El {enemy} salvaje está recargando!',
        caught: '¡Atrapaste a {enemy}! ¡Bien hecho!',
        defeated: '¡Derrotaste al {enemy} salvaje! {xp}',
        btn_catch: 'Atrapar',
        btn_defeat: 'Derrotar',
        btn_continue: 'Continuar',
        btn_next_battle: 'Siguiente combate',
        btn_finish: 'Finalizar',
        searching: 'Buscando un Pokémon salvaje…',
        rare_near: '¡Algo muy raro se acerca…!',
        choice_help: 'Atrápalo o derrótalo para ganar {xp} XP.',
        saved: 'Guardado en tu partida.',
        unfinished: '¡El {enemy} salvaje sigue en pie, pero no quedan repasos!',
        unfinished_help: 'Tus repasos siguen en la cola. Repasa más en el móvil o en AnkiWeb y sincroniza.',
        unfinished_switch: 'Tus repasos siguen en la cola. Repasa más en el móvil o elige a otro atacante.',
        lost_help: 'Continuar termina el combate y gasta sus repasos.',
        lost_switch: 'Otro atacante puede intentarlo. Continuar termina el combate y gasta sus repasos.',
    },
};
MOBILE_I18N.es_latam = MOBILE_I18N.sp;

function mt(key, vars) {
    const table = MOBILE_I18N[window.__ankimonLang] || MOBILE_I18N.en;
    let s = table[key] || MOBILE_I18N.en[key] || key;
    if (vars) {
        for (const k in vars) {
            s = s.split('{' + k + '}').join(vars[k]);
        }
    }
    return s;
}

// Pull the language out of whatever payload Python last pushed.
function absorbLang(payload) {
    if (payload && typeof payload.language === 'string' && payload.language) {
        window.__ankimonLang = payload.language;
    }
}

// Localize the static battle-action buttons (their labels are also reset
// dynamically mid-battle, but the resting state comes from the HTML).
function applyMobileBattleI18n() {
    const map = {
        'replay-catch-btn': 'btn_catch',
        'replay-defeat-btn': 'btn_defeat',
        'replay-next-btn': 'btn_next_battle',
    };
    for (const id in map) {
        const el = document.getElementById(id);
        if (el) el.textContent = mt(map[id]);
    }
}

const byId = id => document.getElementById(id);
const count = (n, word) => `${Number(n).toLocaleString()} ${word}${n === 1 ? '' : 's'}`;
const gain = (n, suffix = '') => `+${Number(n || 0).toLocaleString()}${suffix}`;

let mobileBridge = null;
let nav = null;
let _currentMobileStatus = null;
let _replayCompanionOverride = null;
// What the last replay saved, shown in the dialogue box after it ends.
let _replayReport = '';
let _syncing = false;

new QWebChannel(qt.webChannelTransport, function(channel) {
    window.parentChannel = channel; // Expose to iframe picker
    mobileBridge = channel.objects.mobile;
    nav = channel.objects && channel.objects.nav;
    window.nav = nav;
    loadStatus();
    if (window.wireNavSwitcher) {
        window.wireNavSwitcher(nav);
    }
});

function loadStatus() {
    if (!mobileBridge) return;
    mobileBridge.getMobileStatus(function(status) {
        render(status);
    });
}

function refreshStatus() {
    if (!mobileBridge || _syncing) return;
    // Not `disabled`, which would take the keyboard focus away.
    const button = byId('sync-btn');
    _syncing = true;
    button.textContent = 'Syncing…';
    _replayReport = '';
    mobileBridge.triggerAnkiSync(function(res) {
        if (!res.success) Menu.alert('Sync didn’t start', res.error);
        mobileBridge.getMobileStatus(function(status) {
            Menu.forget();
            render(status);
            _syncing = false;
            button.textContent = 'Sync & Refresh';
        });
    });
}

// The panel above the queue says why rewards wait, or that the shared game is
// ready. Undo is in the title row, for the last action only.
function renderHandoff(status) {
    const compare = byId('compare-mobile');
    byId('mobile-handoff').hidden = !(status.hold || status.paired);
    document.body.classList.toggle('on-hold', Boolean(status.hold));
    compare.hidden = !status.compare;
    byId('entrances-btn').hidden = !status.entrances;
    compare.onclick = () => mobileBridge.compareMobileSaves();
    document.querySelectorAll('.actions-box button').forEach(btn => {
        btn.disabled = Boolean(status.hold);
    });
    byId('handoff-title').textContent = status.error ? 'Reviews couldn’t be loaded'
        : status.hold ? 'Mobile rewards paused' : 'Shared game ready';
    byId('handoff-detail').textContent = status.hold
        || 'Resolve reviews on either computer. Let sync finish before switching.';
    renderUndo(status);
}

function renderUndo(status) {
    const undo = byId('undo-mobile');
    const action = status.undo;
    undo.hidden = !action || Boolean(status.hold);
    byId('last-action').textContent = '';
    if (undo.hidden) return;

    const reviews = count(action.reviews, 'review');
    const sync = status.paired ? ' Sync before switching computers.' : '';
    if (action.kind === 'dismiss') {
        byId('last-action').textContent = `You dismissed ${reviews} without rewards.`;
        undo.dataset.help = `Put the ${reviews} you dismissed back in the queue.|${sync.trim()}`;
    } else {
        byId('last-action').textContent = `You resolved ${reviews}. The rewards are in your game.`;
        undo.dataset.help = `Take back the rewards of the last ${reviews} and queue them again.`
            + `|This works while the rewards are unchanged.${sync}`;
    }
    undo.onclick = () => {
        if (_undoing) return;
        _undoing = true;
        _replayReport = '';
        mobileBridge.undoMobileAction(action.id);
    };
}

// Python calls this once the player has answered.
let _undoing = false;
window.mobileUndone = function(result) {
    _undoing = false;
    Menu.forget();
    const problem = result.error || result.message;
    if (problem) Menu.alert('Undo didn’t go through', problem);
    if (!result.cancelled) loadStatus();
};

// The shell calls this when the screen opens, perhaps on another profile.
window.initializeMobile = function(status) {
    _replayReport = '';
    render(status);
};

window.liveRefreshMobile = function(status) {
    render(status);
};

window.updateMobileEstimates = function(estimates) {
    if (_currentMobileStatus && !estimates.error) {
        _currentMobileStatus.estimates = estimates;
        _currentMobileStatus.estimates_loading = false;
    }
    renderEstimates(estimates);
};

window.onResolveNextReady = function(result) {
    absorbLang(result);
    if (!_replayRunning) return;
    if (result.done) {
        finishReplay();
        return;
    }
    if (result.error) {
        stopReplay(result.error);
        return;
    }
    renderReplayBattle(result);
};


function render(status) {
    absorbLang(status);
    // A replay sets its own labels, such as Continue and Finish.
    if (!_replayRunning) applyMobileBattleI18n();

    if (status.error) {
        // Keep the last good status, and nothing to press but Sync & Refresh.
        renderHandoff({hold: status.error, error: true});
        document.querySelectorAll('.team-card').forEach(tile => { tile.disabled = true; });
        if (!_replayRunning) {
            leaveReplay();
            byId('commands').hidden = true;
            Menu.say('Something went wrong while loading.', 'Press Sync & Refresh to try again.', 'quick-ball');
        }
        return;
    }
    _currentMobileStatus = status;
    renderHandoff(status);

    if (_replaySave && status.save !== _replaySave) {
        // Another profile or save is open now. The replay belongs to the old one.
        _replayRunning = false;
        _currentReplayResult = null;
        _replaySave = '';
        _replayReport = '';
        forgetDiscovery();
        clearReplayTimeouts();
        applyMobileBattleI18n();
    }
    if (_replayRunning) {
        updateReplayCounter(status.pending_count);
        return;
    }
    showState(status.pending_count === 0 ? 'empty' : 'pending', status);
}

function leaveReplay() {
    RareEntrance.stop();
    byId('state-replay').classList.remove('active');
    document.body.classList.remove('in-replay');
    byId('page-title').textContent = 'Mobile & Web Reviews';
}

function showState(name, data) {
    document.querySelectorAll('.state-container').forEach(el => el.classList.remove('active'));
    leaveReplay();
    byId(`state-${name}`).classList.add('active');
    if (name === 'pending') fillPending(data);

    const inReplay = name === 'replay';
    if (inReplay) {
        document.body.classList.add('in-replay');
        byId('page-title').textContent = 'Battle replay';
    }
    byId('commands').hidden = name === 'empty';
    if (inReplay) return;

    if (name === 'empty') {
        Menu.say(_replayReport || 'You’re all caught up.', 'Review on your phone or AnkiWeb, then press Sync & Refresh.', 'poke-ball');
    } else if (data.hold) {
        Menu.say('These reviews are safe and still waiting.', 'Nothing is added to your game while rewards are paused.', 'quick-ball');
    } else {
        const waiting = `${count(data.pending_count, 'review')} ${data.pending_count === 1 ? 'is' : 'are'} waiting.`;
        if (_replayReport) Menu.say(_replayReport, `${waiting} Start Replay continues from here.`, 'quick-ball');
        else Menu.say(`${waiting} What will you do?`, 'Their rewards are not in your game yet.', 'quick-ball');
    }
    Menu.refresh();
}

function fillPending(data) {
    byId('pending-count').textContent = count(data.pending_count, 'review');
    renderGrades(data.ease_breakdown || {}, data.unused_grades || []);
    renderBattleSettings(data);
    renderEstimates(data.estimates_loading ? null : data.estimates || {});
    renderTeam((data.team_status && data.team_status.team) || [], Boolean(data.hold));
}

const AUTO_BATTLE_HELP = {
    1: 'Catch every wild Pokémon. Catching gives no Pokémon XP.',
    2: 'Defeat wild Pokémon for XP. Shiny, wishlist and always-caught ones are still caught.',
};
const THIS_PAGE_ONLY = 'Only for mobile and web reviews. Your battle settings stay as they are.';

// Auto-Resolve All has its own two settings, apart from those in Settings.
function renderBattleSettings(data) {
    const onHold = Boolean(data.hold);
    byId('auto-battle').value = data.auto_battle;
    byId('catch-rare').setAttribute('aria-checked', Boolean(data.catch_rare));
    byId('catch-rare').firstElementChild.textContent = data.catch_rare ? 'On' : 'Off';
    document.querySelectorAll('#battle-settings :is(button, select)').forEach(control => { control.disabled = onHold; });

    const missing = data.catch_new_scope === 'collection' ? 'missing from your PC' : 'you have never caught';
    const paused = 'This can’t change while rewards are paused.';
    byId('auto-battle-row').dataset.help = onHold ? paused
        : `${AUTO_BATTLE_HELP[data.auto_battle] || `Catch Pokémon ${missing} and defeat the rest for XP.`}|${THIS_PAGE_ONLY}`;
    byId('catch-rare-row').dataset.help = onHold ? paused
        : data.catch_rare
            ? `Always caught: ${(data.rare_kinds || []).join(', ')}.|Pick the tiers in Settings. This switch is only for mobile and web reviews.`
            : `Rare Pokémon follow Auto-Battle like any other.|${THIS_PAGE_ONLY}`;
}

function saveBattleSetting(name, value, save) {
    if (!mobileBridge || _currentMobileStatus.hold) return;
    // Show the choice at once, then load what was saved.
    _currentMobileStatus[name] = value;
    renderBattleSettings(_currentMobileStatus);
    renderEstimates(null);
    Menu.refresh();
    mobileBridge[save](value, res => {
        if (!res.success) Menu.alert('Setting not saved', res.error);
        loadStatus();
    });
}

// A click anywhere on a row takes the next choice or flips the switch.
byId('auto-battle-row').onclick = event => {
    const choice = byId('auto-battle');
    const step = event.target.closest('.previous') ? choice.length - 1 : 1;
    if (event.target !== choice) saveBattleSetting('auto_battle', Number(choice.options[(choice.selectedIndex + step) % choice.length].value), 'setAutoBattle');
};
byId('auto-battle').onchange = event => saveBattleSetting('auto_battle', Number(event.target.value), 'setAutoBattle');
byId('catch-rare-row').onclick = () => saveBattleSetting('catch_rare', !_currentMobileStatus.catch_rare, 'setCatchRare');

const NOT_CAUGHT = 'These Pokémon have not been caught yet, results might differ.';

// Hard and Easy leave the page if the player doesn't use them. Python only says
// so when none are waiting, so the grades always add up.
function renderGrades(grades, unused) {
    const shown = [[1, 'again', '--danger'], [2, 'hard', '--hp-half'], [3, 'good', '--accent-blue'], [4, 'easy', '--hp']]
        .filter(([ease, name]) => {
            const cell = byId(`ease-${name}`);
            cell.textContent = Number(grades[ease] || 0).toLocaleString();
            cell.parentElement.hidden = unused.includes(ease);
            return !cell.parentElement.hidden;
        });
    renderBar('grade-bar', shown.map(([ease, , fill]) => ({part: grades[ease] || 0, fill})));
}

// The line under a title shows its data. Parts keep their place, so they can grow.
function renderBar(id, parts) {
    const bar = byId(id);
    const wanted = parts.filter(({part = 1}) => part > 0);
    while (bar.children.length > wanted.length) bar.lastChild.remove();
    wanted.forEach(({part = 1, fill = '--accent-blue', off = false}, i) => {
        const segment = bar.children[i] || bar.appendChild(make('i'));
        segment.style.setProperty('--part', part);
        segment.style.setProperty('--fill', `var(${fill})`);
        segment.classList.toggle('off', off);
    });
}

// `estimates` is null while they are being calculated.
function renderEstimates(estimates) {
    const ready = estimates && !estimates.error;
    const partial = ready && estimates.is_truncated;
    byId('estimates-note').textContent = partial ? 'Rough guess' : ready ? '' : estimates ? 'Unavailable' : 'Calculating…';
    byId('estimates-heading').dataset.help = 'The blue part of the line is what you should catch, out of every wild Pokémon you meet.|'
        + (partial ? `Only the first ${estimates.simulated_reviews} reviews were tested. The rest is a guess.` : 'Results may differ.');
    const show = (id, text) => { byId(id).textContent = ready ? text : estimates ? '–' : '…'; };
    const {xp, encounters, catches, cash, caught_list: caught = []} = estimates || {};
    show('est-xp', gain(xp));
    show('est-encounters', Number(encounters || 0).toLocaleString());
    show('est-catches', Number(catches || 0).toLocaleString());
    show('est-cash', gain(cash, '¥'));

    // Blue is what you catch, out of everything you meet. Hollow means no estimate.
    renderBar('estimate-bar', ready && encounters
        ? [{part: catches || 0}, {part: Math.max(encounters - (catches || 0), 0), fill: '--line'}]
        : [{off: true}]);

    // The list opens in a pop-up. It covers the first 100 reviews.
    byId('show-catches').hidden = !(ready && caught.length);
    byId('caught-list').replaceChildren(ready ? caughtTable(caught, '') : '');
    byId('truncation-note').textContent = partial
        ? `${NOT_CAUGHT} This list covers the first ${estimates.simulated_reviews} of ${count(estimates.total_reviews, 'review')}.` : NOT_CAUGHT;
}

function showCatches() {
    Menu.show(byId('catches-modal'), () => byId('catches-modal').close());
}

function make(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
}

// A table of catches. Results also list the CP.
function caughtTable(caught, none, showCp) {
    if (!caught.length) return make('p', 'note', none);
    const table = make('table', 'px-table');
    const row = (parent, tag, cells) => {
        const line = parent.insertRow();
        cells.forEach(([className, text]) => line.appendChild(make(tag, className, text)));
        return line;
    };
    row(table.createTHead(), 'th', [['', 'Pokémon'], ['', 'Tier'], ['number', 'Level'], ...(showCp ? [['number', 'CP']] : [])]);
    const body = table.createTBody();
    caught.forEach(pokemon => {
        const tier = pokemon.tier && pokemon.tier !== 'Normal' ? pokemon.tier : '–';
        const line = row(body, 'td', [
            ['name'], [tier === '–' ? 'none' : '', tier], ['number', pokemon.level],
            ...(showCp ? [['number', Number(pokemon.cp || 10).toLocaleString()]] : []),
        ]);
        setPokemonName(line.cells[0], pokemon.name, pokemon.shiny);
    });
    return table;
}

// Fall back from the animated sprite to the still one, then to the placeholder.
function setSprite(image, path) {
    image.onerror = () => {
        if (image.src.includes('_gif')) {
            image.src = image.src.replace('_gif', '').replace('.gif', '.png');
        } else {
            image.onerror = null;
            image.src = '../user_files/sprites/front_default/0.png';
        }
    };
    image.src = path;
}

// A tile with a sprite, a name and one more line.
function memberTile(prefix, member, line) {
    const tile = make('button', `${prefix}-card px-tile`);
    tile.type = 'button';
    const image = tile.appendChild(make('img', `${prefix}-sprite`));
    image.alt = '';
    setSprite(image, member.sprite_path);
    setPokemonName(tile.appendChild(make('span', `${prefix}-name`)), member.name, member.shiny, member.gift);
    tile.appendChild(make('small', `${prefix}-line`, line));
    return tile;
}

function renderTeam(team, onHold) {
    const grid = byId('team-grid');
    // Keep the tiles when only the switches changed, so the cursor stays put.
    const key = JSON.stringify(team.map(({inactive, ...member}) => member));
    if (grid.dataset.team !== key) {
        grid.dataset.team = key;
        grid.replaceChildren(...team.map(member => {
            const tile = memberTile('team', member, `Lv ${member.level}`);
            tile.classList.add('px-switch');
            tile.dataset.icon = 'poke-ball';
            tile.dataset.off = 'Your team can’t change while rewards are paused.';
            tile.onclick = () => toggleMobileCompanion(member.individual_id);
            return tile;
        }));
    }
    renderBar('team-bar', team.map(member => ({off: Boolean(member.inactive)})));
    const nobody = team.every(member => member.inactive);
    team.forEach((member, i) => {
        const tile = grid.children[i];
        tile.disabled = onHold;
        tile.setAttribute('aria-pressed', !member.inactive);
        tile.sentence = [pokemonName(member.name, member.shiny, member.gift), member.inactive ? ' will sit out.' : ' will battle.'];
        tile.dataset.help = !member.inactive ? '|Press to let it sit out.'
            : nobody ? '|With nobody picked, your main Pokémon battles alone.' : '|Press to bring it back.';
    });
}

function toggleMobileCompanion(individualId) {
    if (!mobileBridge) return;

    // Flip the switch at once, then load what was saved.
    const team = _currentMobileStatus.team_status.team;
    const member = team.find(other => other.individual_id === individualId);
    member.inactive = !member.inactive;
    renderTeam(team, false);
    renderEstimates(null);
    Menu.refresh();

    mobileBridge.toggleMobileCompanion(individualId, function(res) {
        if (!res.success) Menu.alert('Team not changed', res.error);
        loadStatus();
    });
}

function dismissAll() {
    if (!mobileBridge) return;
    Menu.confirm({
        title: 'Dismiss all reviews?',
        text: `${count(_currentMobileStatus ? _currentMobileStatus.pending_count : 0, 'review')} will be cleared without any rewards.`,
        note: 'You can undo this until your next mobile action.',
        action: 'Dismiss All',
        onConfirm() {
            _replayReport = '';
            Menu.forget();
            mobileBridge.dismissAll(function(result) {
                if (result.success) {
                    loadStatus();
                } else {
                    Menu.alert('Reviews not dismissed', result.error);
                }
            });
        },
    });
}

function resolveAll() {
    if (!mobileBridge) return;
    const total = _currentMobileStatus ? _currentMobileStatus.pending_count : 0;
    Menu.confirm({
        title: 'Auto-resolve all battles?',
        text: `Ankimon will battle ${count(total, 'review')} with your current collection and settings. Results may differ from the estimate.`,
        note: 'Wait until it finishes before reviewing on this computer, or you could lose progress.',
        action: 'Auto-Resolve All',
        onConfirm: () => runChunkedResolve(total),
    });
}

let _isResolvePaused = false;
// Closes the "Stop auto-resolving?" pop-up if the run ends under it.
let _closeStopConfirm = null;

function showResolvePaused(paused) {
    _isResolvePaused = paused;
    byId('resolve-pause-btn').textContent = paused ? 'Resume' : 'Pause';
    byId('resolve-progress-title').textContent = paused ? 'Auto-resolve paused' : 'Auto-resolving battles';
}

function togglePauseResolve() {
    if (!mobileBridge) return;
    if (_isResolvePaused) {
        mobileBridge.resumeBulkResolve(() => showResolvePaused(false));
    } else {
        mobileBridge.pauseBulkResolve(() => showResolvePaused(true));
    }
}

function stopResolve() {
    if (!mobileBridge) return;
    _closeStopConfirm = Menu.confirm({
        title: 'Stop auto-resolving?',
        text: 'Everything earned so far is saved. The current battle isn’t, so its reviews stay in the queue with the unused ones.',
        action: 'Stop',
        // The worker stops by itself, and the poller below picks up the result.
        onConfirm: () => mobileBridge.stopBulkResolve(function() {}),
    });
}

function runChunkedResolve(totalReviews) {
    if (totalReviews <= 0) return;
    if (!mobileBridge) return;

    _replayReport = '';
    showResolvePaused(false);
    const progressModal = byId('resolve-progress-modal');
    Menu.show(progressModal);

    function updateProgress(proc, total, encs) {
        const percent = Math.min(100, Math.round(proc * 100 / (total || 1)));
        byId('resolve-progress-text').textContent = `${Number(proc).toLocaleString()}/${Number(total).toLocaleString()}`;
        byId('resolve-progress-encounters').textContent = Number(encs || 0).toLocaleString();
        setLevel(byId('resolve-progress-bar'), percent);
    }

    updateProgress(0, totalReviews, 0);

    // Start background thread execution
    mobileBridge.startBulkResolve(function() {
        // Poll for progress updates
        let poller = setInterval(function() {
            mobileBridge.getBulkResolveProgress(function(progress) {
                if (!poller) return;  // A reply that was under way when the run ended.
                updateProgress(progress.processed, progress.total, progress.resolved);
                showResolvePaused(Boolean(progress.paused));

                if (progress.done) {
                    clearInterval(poller);
                    poller = null;
                    if (_closeStopConfirm) _closeStopConfirm();
                    progressModal.close();
                    if (progress.error) {
                        Menu.alert('Auto-resolve stopped', progress.error);
                    } else {
                        showSummaryModal(progress);
                    }
                    loadStatus();
                }
            });
        }, 150);
    });
}

function setLevel(meter, value, max = 100) {
    // The least there can be still shows.
    meter.style.setProperty('--level', value > 0 ? `max(5px, ${value * 100 / max}%)` : '0%');
    meter.setAttribute('aria-valuemin', 0);
    meter.setAttribute('aria-valuemax', max);
    meter.setAttribute('aria-valuenow', value);
}

function showSummaryModal(result) {
    const battles = result.resolved || 0;
    const kept = result.unfinished_reviews || 0;
    byId('summary-text').textContent = !kept
        ? (battles ? 'These rewards are now in your game.' : 'It stopped before the first battle, so nothing changed.')
        : (battles ? 'These rewards are now in your game. The last battle isn’t over' : 'The first battle isn’t over')
            + `, so its ${count(kept, 'review')} ${kept === 1 ? 'stays' : 'stay'} in the queue.`;
    byId('modal-summary-xp').textContent = gain(result.xp_gained);
    byId('modal-summary-encounters').textContent = battles.toLocaleString();
    byId('modal-summary-catches').textContent = Number(result.catches || 0).toLocaleString();
    byId('modal-summary-cash').textContent = gain(result.cash_gained, '¥');
    byId('modal-summary-trainer-xp').textContent = gain(result.trainer_xp_gained);
    byId('modal-summary-caught-list').replaceChildren(caughtTable(result.caught_list || [], 'No Pokémon caught.', true));
    Menu.show(byId('summary-modal'), closeSummaryModal);
}

function closeSummaryModal() {
    byId('summary-modal').close();
    loadStatus();
}

// ===== Replay State =====

let _replayRunning = false;
// Battles and rewards saved since this replay started, and the save it plays on.
let _replaySaved = null;
let _replaySave = '';
// The rare Pokémon that already had its entrance.
let _rareMet = '';
let _currentReplayResult = null;
let _replayTimeouts = [];
// The replay commit waiting for its result, as {id, handle(result)}.
let _replayCommit = null;
let _commitSequence = 0;

function clearReplayTimeouts() {
    _replayTimeouts.forEach(clearTimeout);
    _replayTimeouts = [];
}

// A battle is lost when the companion faints while the enemy is still standing.
// Mirrors mobile_sync's companion_fainted (comp_hp_after <= 0) resolution.
function replayCompanionFainted(result) {
    const turns = (result && result.turns) || [];
    if (turns.length === 0) return false;
    const last = turns[turns.length - 1];
    return last.comp_hp <= 0 && last.enemy_hp > 0;
}

function startReplay() {
    _replayCompanionOverride = null;
    if (!mobileBridge) return;
    _replayRunning = true;
    _replayReport = '';
    _replaySaved = {battles: 0, caught: 0, xp: 0, cash: 0};
    _rareMet = '';
    clearReplayTimeouts();
    // Get total count from current pending status before starting
    mobileBridge.getMobileStatus(function(status) {
        if (status.error) {
            _replayRunning = false;
            render(status);
            return;
        }
        _currentMobileStatus = status;
        _replaySave = status.save;
        // The team may have changed since the previous replay session. Draw it
        // now, so the scene keeps its size when the first battle starts.
        byId('replay-team-selector').replaceChildren();
        renderReplayTeamSelector('');
        byId('state-replay').classList.add('searching');
        byId('replay-choice-controls').classList.add('hidden');
        byId('replay-next-btn').classList.add('hidden');
        showState('replay');
        Menu.narrate(mt('searching'));
        updateReplayCounter(status.pending_count);
        // Kick off the first battle
        loadNextBattle();
    });
}

// What the replay saved, for the dialogue box: "3 battles saved: +960 XP, 1 caught."
function describeReplay(verb) {
    const {battles, caught, xp, cash} = _replaySaved || {battles: 0};
    if (!battles) return `Replay ${verb}. No battles were saved.`;
    const rewards = [xp && gain(xp, ' XP'), cash && gain(cash, '¥'), caught && `${caught} caught`].filter(Boolean).join(', ');
    return `Replay ${verb}. ${count(battles, 'battle')} saved${rewards ? `: ${rewards}` : ''}.`;
}

function finishReplay() {
    showDiscovery();
    _replayRunning = false;
    _replayReport = describeReplay('finished');
    loadStatus();
}

function stopReplay(error) {
    _replayRunning = false;
    _replayReport = describeReplay('stopped');
    Menu.alert('Replay stopped', error);
    loadStatus();
}

function loadNextBattle() {
    // The previous battle is settled; never commit it again from here on.
    _currentReplayResult = null;
    if (!mobileBridge || !_replayRunning) return;
    // Disable button while loading
    const btn = document.getElementById('replay-next-btn');
    if (btn) { btn.disabled = true; btn.textContent = mt('btn_next_battle'); }

    const companionOverrideId = _replayCompanionOverride || "";
    _replayCompanionOverride = null;

    mobileBridge.resolveNext(companionOverrideId, function(result) {
        if (result && result.loading) {
            return;
        }
        if (result && result.busy) {
            // A battle is still being saved; ask again shortly.
            _replayCompanionOverride = companionOverrideId || null;
            _replayTimeouts.push(setTimeout(loadNextBattle, 250));
            return;
        }
        if (result.done) {
            finishReplay();
            return;
        }
        if (result.error) {
            stopReplay(result.error);
            return;
        }
        renderReplayBattle(result);
    });
}

// The name of a shiny Pokémon or a gift is in foil. Only screen readers get the words.
function pokemonName(name, shiny, gift, tag = 'span') {
    if (!shiny && !gift) return name || '';
    const foil = make(tag, [shiny && 'px-shiny', gift && 'px-gift'].filter(Boolean).join(' '));
    foil.append(make('span', 'sr-only', `${shiny ? 'Shiny ' : ''}${gift ? 'Gift ' : ''}`), name);
    return foil;
}

const strong = (name, shiny, gift) => pokemonName(name, shiny, gift, 'strong').outerHTML || `<strong>${escapeHtml(name)}</strong>`;

function setPokemonName(label, name, shiny, gift) {
    label.replaceChildren(pokemonName(name, shiny, gift));
}

// The colors, their limits and the mirrored number are those of the reviewer's HUD.
function setHp(side, hp, max) {
    const bar = byId(`replay-${side}-hp`);
    bar.classList.toggle('low', hp <= max / 4);
    bar.classList.toggle('half', hp > max / 4 && hp <= max / 2);
    setLevel(bar, hp, max);
    const label = byId(`replay-${side}-hp-text`);
    const text = left => (side === 'enemy' ? `${left}/${max} HP` : `HP ${left}/${max}`);
    label.textContent = text(hp);
    label.dataset.full = text(max);
}

function renderReplayBattle(result) {
    _currentReplayResult = result;
    clearReplayTimeouts();
    byId('state-replay').classList.remove('searching');

    // Hide controls initially during animation sequence
    const nextBtn = document.getElementById('replay-next-btn');
    if (nextBtn) { nextBtn.classList.add('hidden'); nextBtn.disabled = true; }
    const choiceBox = document.getElementById('replay-choice-controls');
    if (choiceBox) { choiceBox.classList.add('hidden'); }

    const {enemy_max_hp: enemyMax, companion_max_hp: playerMax} = result;
    setHp('enemy', enemyMax, enemyMax);
    setHp('player', playerMax, playerMax);

    // Reset sprites and names
    const enemySprite = document.getElementById('replay-enemy-sprite');
    setSprite(enemySprite, result.enemy_sprite || `../user_files/sprites/front_default/${result.enemy_id}.png`);
    enemySprite.className = ''; // remove caught/fainted fade classes

    const playerSprite = document.getElementById('replay-player-sprite');
    if (result.companion_sprite) setSprite(playerSprite, result.companion_sprite);
    playerSprite.className = ''; // remove fainted-fade class

    setPokemonName(
        document.getElementById('replay-enemy-name'), result.enemy_name || '???', result.enemy_shiny
    );
    document.getElementById('replay-enemy-level').textContent = `Lv ${result.enemy_level}`;

    setPokemonName(
        document.getElementById('replay-player-name'), result.companion_name || 'Companion', result.companion_shiny, result.companion_gift
    );
    document.getElementById('replay-player-level').textContent = `Lv ${result.companion_level}`;

    // Render the compact selector
    renderReplayTeamSelector(result.companion_id);

    byId('replay-enemy-tier').textContent = (result.enemy_tier && result.enemy_tier !== 'Normal') ? result.enemy_tier : '';

    // Restart the entry animations
    const enemyCard = document.querySelector('.enemy-side');
    const playerCard = document.querySelector('.player-side');
    const slideIn = () => {
        for (const card of [enemyCard, playerCard]) {
            card.classList.remove('slide-in', 'damaged', 'attack-dash');
            void card.offsetWidth;
            card.classList.add('slide-in');
        }
    };

    byId('replay-catch-flash').classList.add('hidden');
    const greet = detail => Menu.narrate(mt('wild_appeared', { enemy: strong(result.enemy_name, result.enemy_shiny) }), detail);

    // Timeline sequence: animate turns list sequentially
    const turns = result.turns || [];

    function animateTurn(idx) {
        if (!_replayRunning) return;
        if (idx >= turns.length) {
            const catchBtn = document.getElementById('replay-catch-btn');
            const defeatBtn = document.getElementById('replay-defeat-btn');
            const others = document.querySelectorAll('.replay-member-card').length > 1;
            if (result.unfinished) {
                // The reviews ran out before anyone fainted. There is nothing to
                // save yet, so they stay in the queue for when there are more.
                Menu.narrate(
                    mt('unfinished', { enemy: strong(result.enemy_name, result.enemy_shiny) }),
                    mt(others ? 'unfinished_switch' : 'unfinished_help')
                );
                Menu.follow(document.querySelector('.command.pause .px-name'));
                return;
            }
            if (replayCompanionFainted(result)) {
                // Companion fainted while the enemy is still standing — the battle
                // was lost, so there is nothing to catch. Nothing is saved until
                // Continue, so another attacker can still try.
                if (choiceBox) {
                    choiceBox.classList.remove('hidden');
                    if (catchBtn) {
                        catchBtn.disabled = true;
                        catchBtn.classList.add('hidden');
                    }
                    if (defeatBtn) {
                        defeatBtn.disabled = false;
                        defeatBtn.textContent = mt('btn_continue');
                    }
                }
                Menu.narrate(
                    mt('companion_lost', { companion: strong(result.companion_name, result.companion_shiny, result.companion_gift), enemy: strong(result.enemy_name, result.enemy_shiny) }),
                    mt(others ? 'lost_switch' : 'lost_help')
                );
                Menu.follow(defeatBtn);
                return;
            }
            // Battle finished, show choice controls
            if (choiceBox) {
                choiceBox.classList.remove('hidden');
                if (catchBtn) {
                    catchBtn.disabled = false;
                    catchBtn.classList.remove('hidden');
                }
                if (defeatBtn) {
                    defeatBtn.disabled = false;
                    defeatBtn.textContent = mt('btn_defeat');
                }
            }
            Menu.narrate(
                mt('enemy_vulnerable', { enemy: strong(result.enemy_name, result.enemy_shiny) }),
                result.xp_gained > 0 ? mt('choice_help', { xp: Number(result.xp_gained).toLocaleString() }) : ''
            );
            Menu.follow(catchBtn);
            return;
        }

        const turn = turns[idx];
        const userRecharging = turn.user_recharging !== undefined ? Boolean(turn.user_recharging) : !turn.user_attack;
        const enemyRecharging = turn.enemy_recharging !== undefined ? Boolean(turn.enemy_recharging) : !turn.enemy_attack;
        
        // 1. Player Attack
        if (!userRecharging) {
            playerCard.classList.add('attack-dash');
        }
        Menu.narrate(
            userRecharging
                ? mt('companion_recharging', { companion: strong(result.companion_name, result.companion_shiny, result.companion_gift) })
                : mt('companion_used', { companion: strong(result.companion_name, result.companion_shiny, result.companion_gift), move: strong(turn.user_attack) })
        );

        const tPlayer = setTimeout(() => {
            playerCard.classList.remove('attack-dash');
            
            // Shake enemy and deplete enemy HP
            if (!userRecharging) {
                enemyCard.classList.add('damaged');
            }
            setHp('enemy', turn.enemy_hp, enemyMax);

            const tEnemyHurt = setTimeout(() => {
                enemyCard.classList.remove('damaged');

                // If enemy fainted, skip enemy turn and finish battle. It may have hit first.
                if (turn.enemy_hp <= 0) {
                    setHp('player', turn.comp_hp, playerMax);
                    animateTurn(idx + 1);
                    return;
                }

                // 2. Enemy Attack
                if (!enemyRecharging) {
                    enemyCard.classList.add('attack-dash');
                }
                Menu.narrate(
                    enemyRecharging
                        ? mt('enemy_recharging', { enemy: strong(result.enemy_name, result.enemy_shiny) })
                        : mt('enemy_used', { enemy: strong(result.enemy_name, result.enemy_shiny), move: strong(turn.enemy_attack) })
                );

                const tEnemyAttack = setTimeout(() => {
                    enemyCard.classList.remove('attack-dash');
                    if (!enemyRecharging) {
                        playerCard.classList.add('damaged');
                    }

                    setHp('player', turn.comp_hp, playerMax);

                    const tPlayerHurt = setTimeout(() => {
                        playerCard.classList.remove('damaged');
                        animateTurn(idx + 1);
                    }, 240);
                    _replayTimeouts.push(tPlayerHurt);

                }, 240);
                _replayTimeouts.push(tEnemyAttack);

            }, 240);
            _replayTimeouts.push(tEnemyHurt);

        }, 240);
        _replayTimeouts.push(tPlayer);
    }

    const start = () => {
        slideIn();
        _replayTimeouts.push(setTimeout(() => animateTurn(0), 100));
    };

    // Another attacker replays the battle, but the entrance plays only once.
    const meeting = `${result.battle_number}:${result.enemy_id}`;
    const kind = result.enemy_entrance;
    const {blast, turn = 0, more_lines: lines} = result.entrance_effects || {};
    const light = {kind, tier: result.enemy_tier, shiny: result.enemy_shiny, lines};
    if (kind && _rareMet !== meeting) {
        _rareMet = meeting;
        for (const card of [enemyCard, playerCard]) card.classList.remove('slide-in', 'damaged', 'attack-dash');
        Menu.narrate(mt('rare_near'));
        RareEntrance.play({...light, blast, turn, onReveal: greet, onEnd: start});
        mobileBridge.entrancePlayed(kind, noteDiscovery);
        return;
    }
    if (kind) RareEntrance.glow(light);
    else RareEntrance.stop();
    greet();
    start();

}

// The bridge pushes each commit's result here once the save has committed
// (or failed). It can arrive before commitReplayOutcome's own reply.
window.onReplayCommitted = function(requestId, res) {
    const commit = _replayCommit;
    if (!commit || commit.id !== requestId) return;
    _replayCommit = null;
    commit.handle(res || {});
};

function chooseOutcome(choice) {
    // One commit at a time: a second click while saving does nothing.
    if (!mobileBridge || !_replayRunning || !_currentReplayResult || _replayCommit) return;

    const catchBtn = document.getElementById('replay-catch-btn');
    const defeatBtn = document.getElementById('replay-defeat-btn');
    if (catchBtn) catchBtn.disabled = true;
    if (defeatBtn) defeatBtn.disabled = true;

    const battle = _currentReplayResult;
    const requestId = Date.now() + "-" + (++_commitSequence);
    const saved = _replaySaved;
    const lost = replayCompanionFainted(battle);
    _replayCommit = {
        id: requestId,
        handle: function(res) {
            if (res.success) {
                saved.battles++;
                saved.cash += res.cash_gained || 0;
                if (res.outcome === 'caught') saved.caught++;
                else if (!lost) saved.xp += res.xp_gained || 0;
            }
            // The player may have left this battle while it was being saved.
            if (!_replayRunning || _currentReplayResult !== battle) {
                if (res.success && !_replayRunning && _replayReport && _replaySaved === saved) {
                    _replayReport = describeReplay('paused');
                    loadStatus();
                }
                return;
            }
            if (!res.success) {
                Menu.alert('Battle not saved', res.error || 'Something went wrong. You can choose again.',
                    () => Menu.follow(lost ? defeatBtn : catchBtn));
                if (res.stale) {
                    // Already saved, or the queue changed: start over from it.
                    pauseReplay();
                    return;
                }
                // Nothing was saved: let the player try again. A lost battle
                // still has nothing to catch.
                if (catchBtn) {
                    catchBtn.disabled = lost;
                    catchBtn.classList.toggle('hidden', lost);
                }
                if (defeatBtn) defeatBtn.disabled = false;
                return;
            }

            const choiceBox = document.getElementById('replay-choice-controls');
            if (choiceBox) {
                choiceBox.classList.add('hidden');
            }

            updateReplayCounter(res.remaining);
            if (typeof res.cash_gained !== 'undefined') {
                battle.cash_gained = res.cash_gained;
            }
            animateResolution(res.outcome, res.xp_gained, res.remaining);
        },
    };

    mobileBridge.commitReplayOutcome(choice, requestId, function(res) {
        // {loading: true}: the result follows through onReplayCommitted.
        if (res && res.loading) return;
        window.onReplayCommitted(requestId, res);
    });
}

function animateResolution(outcome, xp_gained, remaining) {
    if (!_replayRunning || !_currentReplayResult) return;

    const result = _currentReplayResult;
    const enemySprite = document.getElementById('replay-enemy-sprite');
    const catchFlash = document.getElementById('replay-catch-flash');
    const nextBtn = document.getElementById('replay-next-btn');
    const enemy = strong(result.enemy_name, result.enemy_shiny);
    const cash = result.cash_gained > 0 ? ` <b>${gain(result.cash_gained, '¥')}</b>` : '';

    if (outcome === 'caught') {
        Menu.narrate(mt('caught', { enemy }) + cash, mt('saved'));
        if (catchFlash) {
            catchFlash.classList.remove('hidden');
            setTimeout(() => catchFlash.classList.add('hidden'), 300);
        }
        enemySprite.classList.add('caught-fade');
    } else if (replayCompanionFainted(result)) {
        // The companion fainted — this encounter was lost, not a victory.
        Menu.narrate(mt('companion_lost', { companion: strong(result.companion_name, result.companion_shiny, result.companion_gift), enemy }) + cash, mt('saved'));
        const playerSprite = document.getElementById('replay-player-sprite');
        if (playerSprite) playerSprite.classList.add('fainted-fade');
    } else {
        Menu.narrate(mt('defeated', { enemy, xp: `<b>${gain(xp_gained, ' XP')}</b>` }) + cash, mt('saved'));
        enemySprite.classList.add('fainted-fade');
    }

    if (nextBtn) {
        nextBtn.classList.remove('hidden');
        if (remaining === 0) {
            nextBtn.textContent = mt('btn_finish');
            nextBtn.onclick = finishReplay;
        } else {
            nextBtn.textContent = mt('btn_next_battle');
            nextBtn.onclick = nextReplayBattle;
        }
        nextBtn.disabled = false;
        Menu.follow(nextBtn);
        // Let the result sink in before showing what this battle uncovered.
        _replayTimeouts.push(setTimeout(showDiscovery, 900));
    }
}

function nextReplayBattle() {
    clearReplayTimeouts();
    if (showDiscovery()) return;
    loadNextBattle();
}

function pauseReplay() {
    _replayRunning = false;
    // A paused battle is never committed; Replay previews it afresh.
    _currentReplayResult = null;
    clearReplayTimeouts();
    _replayReport = describeReplay('paused');
    showDiscovery();
    // Return to pending state (or empty if all resolved)
    loadStatus();
}

// Always the number the database gave us: one battle can use several rounds of
// reviews, so it can't be worked out from the battles on this page.
function updateReplayCounter(remaining) {
    byId('replay-battle-counter').textContent = `${count(remaining, 'review')} left`;
}

function renderReplayTeamSelector(activeCompanionId) {
    const container = document.getElementById('replay-team-selector');
    if (!container) return;

    if (!_currentMobileStatus || !_currentMobileStatus.team_status || !_currentMobileStatus.team_status.team) {
        container.innerHTML = '';
        return;
    }

    const team = _currentMobileStatus.team_status.team;
    
    // Only build team selector DOM cards once
    if (container.children.length === 0) {
        team.forEach(member => {
            const card = memberTile('replay-member', member, member.inactive ? 'Not in Team' : `Lv ${member.level}`);
            card.classList.toggle('inactive', Boolean(member.inactive));
            card.dataset.individualId = member.individual_id;

            card.onclick = function() {
                if (card.classList.contains('chosen')) return;
                // Never swap the battle while its outcome is being saved.
                if (_replayCommit) return;

                // Re-simulate with new companion
                _replayCompanionOverride = member.individual_id;
                mobileBridge.resolveNext(member.individual_id, function(result) {
                    if (result && (result.loading || result.busy)) {
                        return;
                    }
                    if (result.error) {
                        Menu.alert('Attacker not changed', result.error);
                        return;
                    }
                    renderReplayBattle(result);
                });
            };

            container.appendChild(card);
        });
    }

    renderBar('attacker-bar', team.map(member => ({
        fill: member.individual_id === (_replayCompanionOverride || activeCompanionId) ? '--accent-blue' : '--line',
        off: Boolean(member.inactive) && member.individual_id !== (_replayCompanionOverride || activeCompanionId),
    })));

    // Update active selections dynamically to avoid complete DOM re-creations
    const cards = container.querySelectorAll('.replay-member-card');
    cards.forEach(card => {
        const indId = card.dataset.individualId;
        const isSelected = _replayCompanionOverride
            ? (_replayCompanionOverride === indId)
            : (activeCompanionId === indId);

        card.classList.toggle('chosen', isSelected);
        card.setAttribute('aria-pressed', isSelected);
    });
}

document.addEventListener('keydown', event => { if (event.key === 'Escape') RareEntrance.skip(); });

function goToMobileReviews() {
    // Already on Mobile Reviews tab
}

function goToHistory() {
    if (nav && typeof nav.openHistory === 'function') {
        nav.openHistory();
    }
}



