// The Leaderboard: Ankimon's own ranking of trainers. leaderboard_bridge.py passes the
// requests on. Names come from other players, so they reach the page as text only.
'use strict';

const ITEMS = '../user_files/sprites/items/';
const TRAINERS = '../addon_sprites/trainers/';
const BOARDS = [
    {id: 'global', name: 'Global', icon: 'relic-crown', period: 'all'},
    {id: 'friends', name: 'Friends', icon: 'luxury-ball', period: 'all', friends: true},
    {id: 'week', name: 'This week', icon: 'comet-shard', period: 'week'},
    {id: 'month', name: 'This month', icon: 'moon-stone', period: 'month'},
];
const COLUMNS = [
    {id: 'rank', name: 'Rank', key: 'rank', up: true},
    {id: 'who', name: 'Trainer', key: 'trainerName', up: true},
    {id: 'score', name: 'Score', key: 'score'},
    {id: 'level', name: 'Level', key: 'level'},
    {id: 'caught', name: 'Caught', key: 'amountPokemon'},
    {id: 'shinies', name: 'Shinies', key: 'shinies'},
    {id: 'dex', name: 'Pokédex', key: 'pokedexEntries'},
];
// Ankimon sends a player's stats every minute or so while they review.
const ONLINE_MS = 5 * 60 * 1000;
const FRESH_MS = 60 * 1000;
const SIZES = [0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];

const byId = id => document.getElementById(id);
const make = (tag, className = '', text = '') => {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    return element;
};
const count = value => value.toLocaleString('en-US');
const place = n => count(n) + (n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');

let bridge = null;
let account = {username: '', sends: false, friends: [], hidden: [], view: {}};
let board = BOARDS[0];
let sort = 'rank';
let order = 'asc';
let search = '';
let loadedAt = 0;
let run = 0;          // The list that is shown. An answer for an older one is dropped.
let firstPage = 1;
let lastPage = 1;
let total = 0;
let size = 50;
let busy = false;
let trainers = new Map();
let me = null;
let won = {latest: {}, wins: {}, won: {}, left: {}};
let active = 0;       // Trainers of the last month
let toFind = false;    // The search gets the focus once the list is there
let current = null;
let opened = null;    // The trainer in the pop-up
let toOpen = null;    // The one whose pop-up opens once the list is there

const list = document.querySelector('.content-scroll');
const rows = byId('rows');

// Requests: a number goes out, and the same one comes back with the answer.
const waiting = new Map();
let requests = 0;
function ask(slot, ...values) {
    return new Promise((resolve, reject) => {
        const number = ++requests;
        waiting.set(number, answer => (answer === null ? reject(new Error('no answer')) : resolve(answer)));
        bridge[slot](number, ...values);
    });
}
function answered(number, answer) {
    const done = waiting.get(number);
    waiting.delete(number);
    if (done) done(JSON.parse(answer));
}

const isMe = trainer => trainer.username === account.username;
const byRank = () => sort === 'rank' && order === 'asc' && !search;

function sprite(trainer, element = document.createElement('img')) {
    element.alt = '';
    element.draggable = false;
    element.style.visibility = trainer.sprite ? '' : 'hidden';
    if (trainer.sprite) element.src = TRAINERS + trainer.sprite;
    else element.removeAttribute('src');
    return element;
}

function makeRow(trainer) {
    const row = make('tr', 'px-row' + (isMe(trainer) ? ' me' : ''));
    row.dataset.username = trainer.username;
    COLUMNS.forEach(column => {
        const cell = make('td', column.id);
        if (column.id === 'rank') {
            const button = make('button', 'px-name', count(trainer.rank));
            button.tabIndex = -1;
            cell.append(button);
        } else if (column.id === 'who') {
            const box = make('div');
            if (account.view.trainers !== false) {
                const face = make('span', 'face');
                face.append(sprite(trainer));
                box.append(face);
            }
            box.append(make('span', 'label' + (account.view.blur && !isMe(trainer) ? ' blur' : ''), trainer.name));
            const wins = Object.hasOwn(won.wins, trainer.username) ? won.wins[trainer.username] : 0;
            if (wins && account.view.medals !== false) {
                const mark = make('img', 'won');
                mark.src = ITEMS + 'relic-gold.png';
                mark.alt = `Won ${wins === 1 ? 'once' : `${wins} times`}`;
                box.append(mark);
            }
            if (account.view.online !== false && trainer.seen && Date.now() - Date.parse(trainer.seen) < ONLINE_MS) {
                const dot = make('span', 'online');
                dot.setAttribute('role', 'img');
                dot.setAttribute('aria-label', 'Reviewing now');
                box.append(dot);
            }
            cell.append(box);
        } else {
            cell.classList.add('number');
            cell.textContent = count(trainer[column.key]);
        }
        row.append(cell);
    });
    return row;
}

function renderFrame() {
    byId('title').textContent = board.name;
    byId('boards').replaceChildren(...BOARDS.map(item => {
        const button = make('button', 'px-nav');
        const icon = make('img', 'icon-item-sprite');
        icon.src = `${ITEMS}${item.icon}.png`;
        icon.alt = '';
        button.append(icon, item.name);
        button.dataset.board = item.id;
        if (item === board) button.setAttribute('aria-current', 'true');
        return button;
    }));
    byId('board-select').replaceChildren(...BOARDS.map(item => new Option(item.name, item.id, false, item === board)));
    byId('headings').replaceChildren(...COLUMNS.map(column => {
        const heading = make('th', column.id + (['rank', 'who'].includes(column.id) ? '' : ' number'));
        heading.scope = 'col';
        if (sort === column.key) heading.setAttribute('aria-sort', order === 'asc' ? 'ascending' : 'descending');
        const button = make('button', '', column.name);
        button.dataset.sort = column.key;
        heading.append(button);
        return heading;
    }));
    byId('show-hidden').classList.toggle('hidden', !account.hidden.length);
    byId('set-up').classList.toggle('hidden', account.sends);
    document.querySelectorAll('.friends-only').forEach(button => button.classList.toggle('hidden', !board.friends));
    showView();
}

// What the player chose about the look: size, font and mini mode
function showView() {
    const scale = SIZES.includes(account.view.size) ? account.view.size : 1;
    for (const table of [byId('board'), byId('mine')]) {
        table.style.zoom = scale;
        table.style.fontFamily = account.view.font ? JSON.stringify(account.view.font) : '';
    }
    byId('size').replaceChildren(...SIZES.map(value =>
        new Option(`${Math.round(value * 100)}%`, value, false, value === scale)));
    document.body.classList.toggle('mini', account.view.mini === true);
    byId('mini').textContent = account.view.mini ? 'Full size' : 'Mini';
}

function setView(name, value) {
    bridge.setView(name, JSON.stringify(value), answer => {
        account = JSON.parse(answer);
        showView();
        showMine();
    });
}

function showPages() {
    byId('page').replaceChildren(...Array.from({length: Math.ceil(total / size)}, (_, i) => new Option(count(i + 1), i + 1)));
    byId('page').classList.toggle('hidden', total <= size);
    byId('to-me').classList.toggle('hidden', !me);
    markPage();
}

// The page of the first visible row
function markPage() {
    const top = list.getBoundingClientRect().top + 40;
    const at = Array.from(rows.children).findIndex(row => row.getBoundingClientRect().bottom > top);
    byId('page').value = firstPage + Math.floor(Math.max(0, at) / size);
}

const fetchPage = page => ask('requestBoard', JSON.stringify(
    {period: board.period, friends: !!board.friends, sort, order, search, page}));

function add(found, before = false) {
    const fresh = found.filter(trainer => !trainers.has(trainer.username));
    fresh.forEach(trainer => trainers.set(trainer.username, trainer));
    const shown = fresh.filter(trainer => isMe(trainer) || !account.hidden.includes(trainer.username));
    rows[before ? 'prepend' : 'append'](...shown.map(makeRow));
}

// Shows the list from `page` on, with `username` in the middle if it is there.
async function load(page = 1, username = null) {
    const id = ++run;
    busy = true;
    current = null;
    const focused = document.activeElement?.dataset;
    const kept = focused?.board ? `[data-board="${focused.board}"]` : focused?.sort ? `[data-sort="${focused.sort}"]` : null;
    renderFrame();
    if (kept) document.querySelector(kept)?.focus();  // It was drawn again.
    try {
        const answer = await fetchPage(page);
        if (id !== run) return;
        firstPage = lastPage = page;
        ({total, size, me} = answer);
        trainers = new Map();
        rows.replaceChildren();
        add(answer.trainers);
        byId('note').textContent = total ? ''
            : search ? 'No trainer has that name.' : 'No trainers are here yet.';
        byId('mine').tBodies[0].replaceChildren(...(me ? [makeRow(me)] : []));
        list.scrollTop = 0;
        loadedAt = Date.now();
        busy = false;
        const row = username && rowOf(username);
        if (row) {
            if (page > 1) await more(-1);
            if (id !== run) return;
            row.scrollIntoView({block: 'center'});
            point(row);
        } else {
            describeBoard();
        }
        // A tall window, or many hidden trainers, can leave room for more.
        if (list.scrollHeight <= list.clientHeight) more(1);
    } catch (error) {
        if (id !== run) return;
        busy = false;
        me = null;
        total = 0;
        trainers = new Map();
        rows.replaceChildren();
        byId('note').textContent = "The leaderboard can't be reached right now.";
        say('Check your connection, then open the ranking again.');
    }
    showMine();
    showPages();
    openWaiting();
}

// Opens a ranking where the player wants to start.
async function start() {
    const id = run + 1;
    await load();
    if (id === run && account.view.startAtMe !== false && me && !toOpen && byRank()) await toMyPlace();
}

async function toMyPlace() {
    if (!me) return;
    const row = byRank() && rowOf(me.username);
    if (row) {
        row.scrollIntoView({block: 'center'});
        point(row);
        return;
    }
    sort = 'rank';
    order = 'asc';
    // Friends all fit on the first page, although their ranks are those of the full list.
    await load(board.friends ? 1 : Math.ceil(me.rank / size), me.username);
}

function openWaiting() {
    if (toFind) {
        toFind = false;
        byId('search').focus();
    }
    const trainer = toOpen;
    toOpen = null;
    if (!trainer) return;
    document.querySelectorAll('dialog[open]').forEach(dialog => dialog.close());
    open(trainer);
}

async function more(step) {
    const page = step > 0 ? lastPage + 1 : firstPage - 1;
    if (busy || page < 1 || (page - 1) * size >= total) return;
    busy = true;
    const id = run;
    try {
        const answer = await fetchPage(page);
        if (id !== run) return;
        const height = list.scrollHeight;
        add(answer.trainers, step < 0);
        if (step < 0) {
            firstPage = page;
            list.scrollTop += list.scrollHeight - height;
        } else {
            lastPage = page;
        }
    } catch (error) {
        // The next scroll asks again.
    }
    if (id === run) busy = false;
}

const rowOf = username => Array.from(rows.children).find(row => row.dataset.username === username);

// The player's own row stays in reach while it is out of sight.
function showMine() {
    const row = me && rowOf(me.username);
    const view = list.getBoundingClientRect();
    const at = row && row.getBoundingClientRect();
    const seen = at && at.bottom > view.top + 40 && at.top < view.bottom;
    byId('mine').classList.toggle('hidden', !me || !!search || !!seen);
}

function say(text, detail = '', icon = `${ITEMS}kings-rock.png`) {
    byId('help-text').textContent = text;
    byId('help-detail').textContent = detail;
    if (byId('help-icon').getAttribute('src') !== icon) byId('help-icon').src = icon;
}

function describeBoard() {
    const last = won.latest[board.period];
    const days = won.left[board.period];
    const winner = [
        last && `${last} won last ${board.period}.`,
        days !== undefined && `${count(days)} ${days === 1 ? 'day' : 'days'} left.`,
        board.id === 'global' && active && `${count(active)} trainers were active in the last month.`,
    ].filter(Boolean).join(' ');
    if (!account.username) say('Add your leaderboard name to see your own place.', winner);
    else if (!account.sends) say("Your stats aren't being sent, so your place stays the same.", winner);
    else if (board.friends && !account.friends.length) say('Choose a trainer in Global to add them as a friend.');
    else if (me) describe(me, winner);
    else say("You aren't in this ranking yet.", winner);
}

function describe(trainer, detail = '') {
    const you = isMe(trainer);
    const gap = trainer.pointsNeeded;
    const next = gap ? `, ${count(gap)} ${gap === 1 ? 'point' : 'points'} from the next place` : '';
    say(`${you ? 'You are' : `${trainer.name} is`} ${place(trainer.rank)}${next}.`,
        detail || `${you ? 'Your' : 'Their'} strongest Pokémon is Lv ${count(trainer.highestLevel)}.`,
        trainer.sprite ? TRAINERS + trainer.sprite : undefined);
}

function point(row) {
    if (row === current) return;
    current?.classList.remove('current');
    current = row;
    row.classList.add('current');
    const trainer = trainers.get(row.dataset.username) || me;
    if (trainer) describe(trainer);
}

// The pop-up about one trainer
async function open(trainer) {
    opened = trainer;
    const you = isMe(trainer);
    const other = !you && me;
    byId('trainer-name').textContent = trainer.name;
    byId('trainer-title').textContent = trainer.title;
    sprite(trainer, byId('trainer-sprite'));
    const head = make('tr');
    if (other) head.append(make('th'), make('th', 'number', 'Them'), make('th', 'number', 'You'));
    byId('stats-head').replaceChildren(head);
    byId('stats').replaceChildren(...COLUMNS.filter(column => column.id !== 'who').map(column => {
        const row = make('tr');
        const [theirs, yours] = [trainer[column.key], other ? other[column.key] : 0];
        const ahead = column.up ? theirs < yours : theirs > yours;
        row.append(make('td', '', column.name), make('td', `number${other && !ahead && theirs !== yours ? ' behind' : ''}`, count(theirs)));
        if (other) row.append(make('td', `number${ahead ? ' behind' : ''}`, count(yours)));
        return row;
    }));
    byId('history').classList.add('hidden');
    const wins = Object.hasOwn(won.won, trainer.username) ? won.won[trainer.username] : [];
    byId('won').classList.toggle('hidden', !wins.length);
    document.querySelector('#won ul').replaceChildren(...wins.map(win => {
        const end = new Date(win.end);
        const day = Number.isNaN(end.getTime()) ? '' : ` that ended on ${end.toLocaleDateString('en-US', {dateStyle: 'medium', timeZone: 'UTC'})}`;
        return make('li', '', `The ${win.period}${day}`);
    }));
    document.querySelector('#trainer .modal-foot').classList.toggle('hidden', you);
    nameButtons();
    if (!byId('trainer').open) byId('trainer').showModal();
    try {
        const ranks = await ask('requestHistory', trainer.username);
        if (opened === trainer && ranks.length > 1) drawHistory(ranks);
    } catch (error) {
        // The pop-up is complete without it.
    }
}

function nameButtons() {
    byId('friend').textContent = account.friends.includes(opened.username) ? 'Remove friend' : 'Add friend';
}

function drawHistory(ranks) {
    const best = Math.min(...ranks);
    const span = Math.max(...ranks) - best;
    const x = i => 2 + (i * 196) / (ranks.length - 1);
    const y = rank => (span ? 6 + ((rank - best) / span) * 52 : 32);
    document.querySelector('#history path').setAttribute('d', ranks.map((rank, i) =>
        (i ? `H${(x(i - 1) + x(i)) / 2}V${y(rank)}H${x(i)}` : `M${x(0)} ${y(rank)}`)).join(''));
    byId('history-from').textContent = place(ranks[0]);
    byId('history-to').textContent = place(ranks[ranks.length - 1]);
    byId('history').classList.remove('hidden');
}

function showHidden() {
    byId('hidden-list').replaceChildren(...account.hidden.map(username => {
        const row = make('div', 'px-row');
        const button = make('button', 'px-button', 'Show again');
        button.addEventListener('click', () => bridge.setHidden(username, false, answer => {
            account = JSON.parse(answer);
            load();
            if (account.hidden.length) showHidden();
            else byId('hidden').close();
        }));
        row.append(make('span', 'label', username), button);
        return row;
    }));
    if (!byId('hidden').open) byId('hidden').showModal();
}

function show(id) {
    board = BOARDS.find(item => item.id === id);
    sort = 'rank';
    order = 'asc';
    start();
}

byId('boards').addEventListener('click', event => {
    const button = event.target.closest('[data-board]');
    if (button) show(button.dataset.board);
});
byId('boards').addEventListener('keydown', event => {
    const step = {ArrowDown: 1, ArrowUp: -1}[event.key];
    const next = step && (step > 0 ? event.target.nextElementSibling : event.target.previousElementSibling);
    if (step) event.preventDefault();
    if (next) next.focus();
});
byId('board-select').addEventListener('change', event => show(event.target.value));
byId('headings').addEventListener('click', event => {
    const button = event.target.closest('[data-sort]');
    if (!button) return;
    const column = COLUMNS.find(item => item.key === button.dataset.sort);
    order = sort === column.key ? (order === 'asc' ? 'desc' : 'asc') : column.up ? 'asc' : 'desc';
    sort = column.key;
    load();
});
rows.addEventListener('pointermove', event => {
    const row = event.target.closest('tr');
    if (row) point(row);
});
rows.addEventListener('click', event => {
    const row = event.target.closest('tr');
    if (row) open(trainers.get(row.dataset.username));
});
byId('mine').addEventListener('pointermove', () => { if (me) describe(me); });
byId('mine').addEventListener('click', toMyPlace);
byId('to-me').addEventListener('click', toMyPlace);
byId('to-top').addEventListener('click', () => (firstPage > 1 ? load() : list.scrollTo(0, 0)));
byId('page').addEventListener('change', event => load(Number(event.target.value)));
byId('size').addEventListener('change', event => setView('size', Number(event.target.value)));
byId('zoom').addEventListener('click', event => {
    const arrow = event.target.closest('.px-arrow');
    const at = byId('size').selectedIndex + (arrow && arrow.classList.contains('next') ? 1 : -1);
    if (arrow && SIZES[at]) setView('size', SIZES[at]);
});
byId('mini').addEventListener('click', () => setView('mini', !account.view.mini));
byId('import').addEventListener('click', () => ask('importFriends').then(answer => {
    if (answer.failed) say("That file can't be read.");
    if (!answer.account) return;
    account = answer.account;
    load().then(() => say(`${count(answer.added)} ${answer.added === 1 ? 'friend' : 'friends'} added.`));
}));
byId('export').addEventListener('click', () => ask('exportFriends').then(answer => {
    if (answer.failed) say("That file can't be saved.");
    if (answer.saved) say('Your friends are saved.');
}));
list.addEventListener('scroll', () => {
    showMine();
    markPage();
    if (list.scrollTop < 300) more(-1);
    if (list.scrollTop + list.clientHeight > list.scrollHeight - 600) more(1);
});
window.addEventListener('resize', showMine);

let typing = 0;
byId('search').addEventListener('input', event => {
    clearTimeout(typing);
    typing = setTimeout(() => {
        const text = event.target.value.trim();
        if (text === search) return;
        search = text;
        load();
    }, 250);
});
document.addEventListener('keydown', event => {
    if (document.querySelector('dialog[open]')) return;
    const field = event.target === byId('search');
    if (event.key === '/' && !field) {
        event.preventDefault();
        byId('search').focus();
    } else if (event.key === 'Escape' && field) {
        event.target.value = '';
        event.target.dispatchEvent(new Event('input'));
        event.target.blur();
    } else if (['ArrowDown', 'ArrowUp'].includes(event.key) && !event.target.closest('#boards, select, .nav-menu')) {
        event.preventDefault();
        if (field) event.target.blur();
        const next = !current ? rows.firstElementChild
            : event.key === 'ArrowDown' ? current.nextElementSibling : current.previousElementSibling;
        if (next) {
            next.scrollIntoView({block: 'center'});
            point(next);
        }
    } else if (event.key === 'Enter' && current && !event.target.closest('button, input, select')) {
        open(trainers.get(current.dataset.username));
    }
});

document.querySelectorAll('dialog').forEach(dialog => dialog.addEventListener('click', event => {
    if (event.target === dialog || event.target.closest('[data-close]')) dialog.close();
}));
byId('friend').addEventListener('click', () => {
    const {username} = opened;
    bridge.setFriend(username, !account.friends.includes(username), answer => {
        account = JSON.parse(answer);
        nameButtons();
        if (board.friends) load();
    });
});
byId('hide').addEventListener('click', () => bridge.setHidden(opened.username, true, answer => {
    account = JSON.parse(answer);
    byId('trainer').close();
    rowOf(opened.username)?.remove();
    current = null;
    renderFrame();
}));
byId('show-hidden').addEventListener('click', showHidden);
byId('website').addEventListener('click', () => bridge.openWebsite());
byId('set-up').addEventListener('click', () => bridge.openAccount());

// The shell calls this each time the player comes to the page.
// `clicked` is a trainer on Anki's home screen, and the ranking that it showed.
window.initializeLeaderboard = (data, clicked = null) => {
    const changed = JSON.stringify(data) !== JSON.stringify(account);
    account = data;
    toOpen = (clicked && clicked.trainer) || null;
    toFind = Boolean(clicked && clicked.find);
    // Their numbers are of that ranking, so the player's have to be too.
    const ranking = clicked && !clicked.find && BOARDS.find(item => item.id === (clicked.ranking === 'all' ? 'global' : clicked.ranking));
    const moved = Boolean(ranking) && ranking !== board;
    if (moved) {
        board = ranking;
        sort = 'rank';
        order = 'asc';
    }
    if (!bridge) return;
    if (toFind && board.friends) show('global');
    else if (moved || changed || Date.now() - loadedAt >= FRESH_MS) start();
    else if (!busy) openWaiting();
};

new QWebChannel(qt.webChannelTransport, channel => {
    bridge = channel.objects.leaderboard;
    bridge.answered.connect(answered);
    window.wireNavSwitcher(channel.objects.nav);
    bridge.getAccount(answer => {
        account = JSON.parse(answer);
        if (!toOpen && !toFind) {
            board = BOARDS.find(item => item.id === (account.view.board === 'all' ? 'global' : account.view.board)) || board;
        }
        start();
        ask('requestActive').then(answer => {
            active = answer;
            if (!current && loadedAt) describeBoard();
        }).catch(() => {});
        ask('requestWinners').then(answer => {
            won = answer;
            rows.querySelectorAll('tr').forEach(row => {
                if (Object.hasOwn(won.wins, row.dataset.username)) {
                    const drawn = makeRow(trainers.get(row.dataset.username));
                    if (row === current) { drawn.classList.add('current'); current = drawn; }
                    row.replaceWith(drawn);
                }
            });
            if (!current && loadedAt) describeBoard();
        }).catch(() => {});
    });
});
