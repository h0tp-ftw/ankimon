// The move-selection page: which move to use, which to overwrite, which to
// keep. Python hands over one payload per question (window.initializeMoves);
// every answer goes back over the WebChannel as a raw move id. Names and
// descriptions come from Python, so everything is built from DOM nodes and
// never from HTML.

(function () {
    'use strict';

    const TYPES = [
        'normal', 'fire', 'water', 'electric', 'grass', 'ice', 'fighting', 'poison',
        'ground', 'flying', 'psychic', 'bug', 'rock', 'ghost', 'dragon', 'dark',
        'steel', 'fairy',
    ];

    const $ = (id) => document.getElementById(id);

    function el(name, attrs = {}, ...children) {
        const node = document.createElement(name);
        for (const [key, value] of Object.entries(attrs)) {
            if (value === null || value === undefined || value === false) continue;
            if (key === 'text') node.textContent = value;
            else if (key === 'class') node.className = value;
            else node.setAttribute(key, value === true ? '' : String(value));
        }
        for (const child of children) if (child) node.append(child);
        return node;
    }

    // The same move identity Python compares with (normalize_move_id).
    const normalize = (id) => String(id).toLowerCase().replaceAll(' ', '').replaceAll('-', '');

    let bridge = null;
    let queued = null;
    let state = null;

    // ---------------- rows ----------------

    const typeLabel = (move) => (move.t ? el('span', {
        class: 'px-type',
        style: `--type: var(--type-${TYPES.includes(move.t) ? move.t : 'normal'})`,
        text: move.tn || move.t,
    }) : el('span', {text: '—'}));

    function moveRow(move, number, pressed) {
        const name = el('span', {class: 'px-name'},
            el('span', {class: 'key', text: number}),
            el('span', {class: 'label', text: move.n}));
        const row = el('button', {
            class: 'moverow',
            type: 'button',
            tabindex: '-1',
            'data-id': move.id,
            'aria-label': `${number}. ${move.n}, ${move.tn}, ${move.cat}, `
                + `Power ${move.power ?? '—'}, Accuracy ${move.acc ?? '—'}, PP ${move.pp ?? '—'}`,
        }, name, typeLabel(move), el('span', {class: 'cat', text: move.cat}),
            el('span', {class: 'number', text: move.power ?? '—'}),
            el('span', {class: 'number', text: move.acc ?? '—'}),
            el('span', {class: 'number pp', text: move.pp ?? '—'}));
        if (pressed !== undefined) {
            row.setAttribute('aria-pressed', String(pressed));
            row.append(el('span', {class: 'px-switch', 'aria-checked': String(pressed), 'aria-hidden': 'true'}));
        }
        return row;
    }

    // Fleeing isn't a move; it keeps only its row, a little below the last one.
    function fleeRow(flee, number) {
        return el('button', {
            class: 'moverow extra',
            type: 'button',
            tabindex: '-1',
            'data-id': flee.id,
            'aria-label': `${number}. ${flee.n}`,
        }, el('span', {class: 'px-name'},
            el('span', {class: 'key', text: number}),
            el('span', {class: 'label', text: flee.n})));
    }

    // ---------------- painting ----------------

    function render(payload) {
        const labels = payload.labels || {};
        const isMoveset = payload.mode === 'moveset';
        state = {
            mode: payload.mode,
            max: payload.max || 4,
            labels,
            rows: [],
            data: [],
            chosen: new Set(),
            current: -1,
            done: false,
        };

        document.title = payload.title || 'Ankimon';
        $('title').textContent = payload.title || '';
        $('close').textContent = labels.close || 'Close';
        // The checklist asks a question, so its answers stand at the bottom;
        // it has no second way out beside them.
        $('close').classList.toggle('hidden', isMoveset);
        $('lead').textContent = payload.lead || '';
        $('lead').classList.toggle('hidden', !payload.lead);

        const current = [];
        const offered = [];
        let number = 1;
        for (const move of payload.moves || []) {
            const row = moveRow(move, number++, isMoveset ? true : undefined);
            current.push(row);
            state.rows.push(row);
            state.data.push(move);
            if (isMoveset) state.chosen.add(normalize(move.id));
        }
        if (payload.flee) {
            const row = fleeRow(payload.flee, number++);
            current.push(row);
            state.rows.push(row);
            state.data.push(payload.flee);
        }
        for (const move of payload.new_moves || []) {
            const row = moveRow(move, number++, false);
            offered.push(row);
            state.rows.push(row);
            state.data.push(move);
        }

        const hasNew = isMoveset && offered.length > 0;
        $('new-heading').textContent = labels.new || 'New moves:';
        $('new-heading').classList.toggle('hidden', !hasNew);
        $('list').replaceChildren(...current);
        $('new-list').replaceChildren(...offered);
        $('empty').classList.toggle('hidden', state.rows.length > 0);

        // The checklist confirms as a whole; the others answer per row.
        $('actions').classList.toggle('hidden', !isMoveset);
        if (isMoveset) {
            $('cancel').textContent = labels.cancel || 'Keep current moves';
            $('confirm').textContent = labels.confirm || 'Confirm';
            refreshCount();
        }
        setCurrent(state.rows.length ? 0 : -1);
    }

    function setCurrent(index) {
        if (index === state.current) return;
        state.current = index;
        for (const row of state.rows) row.classList.remove('current');
        if (index >= 0 && index < state.rows.length) {
            const row = state.rows[index];
            row.classList.add('current');
            row.scrollIntoView({block: 'nearest'});
            $('help').textContent = state.data[index].desc || state.data[index].n;
        } else {
            $('help').textContent = '';
        }
    }

    function refreshCount() {
        const count = state.chosen.size;
        $('counter').textContent =
            `${count}/${state.max} ${state.labels.counter || 'moves selected'}`;
        // Exactly four, like the games: the page only opens on a full set,
        // so confirming can never keep fewer moves than the Pokémon had.
        $('confirm').disabled = count !== state.max;
    }

    // ---------------- answers ----------------

    const cancel = () => {
        if (bridge?.cancel) bridge.cancel();
    };

    function activate(index) {
        if (!state || state.done || index < 0 || index >= state.rows.length) return;
        const row = state.rows[index];
        if (state.mode === 'moveset') {
            const pressed = row.getAttribute('aria-pressed') !== 'true';
            row.setAttribute('aria-pressed', String(pressed));
            row.querySelector('.px-switch').setAttribute('aria-checked', String(pressed));
            const id = normalize(row.dataset.id);
            if (pressed) state.chosen.add(id);
            else state.chosen.delete(id);
            refreshCount();
            return;
        }
        state.done = true; // Latch the choice; a repeated input is harmless.
        if (bridge?.choose) bridge.choose(row.dataset.id);
    }

    function confirmMoveset() {
        if (!state || state.done || $('confirm').disabled) return;
        const chosen = [];
        for (const row of state.rows) {
            if (row.getAttribute('aria-pressed') === 'true') chosen.push(row.dataset.id);
        }
        state.done = true;
        if (bridge?.chooseMoveset) bridge.chooseMoveset(JSON.stringify(chosen));
    }

    // ---------------- input ----------------

    // The arrows work like a D-pad, digits pick a row, Enter works the current
    // one, and Escape keeps the moves the Pokémon already has. Ctrl/Alt/Meta
    // chords belong to Anki or another add-on; Shift stays, so AZERTY-style
    // layouts that reach their digit row with Shift can pick too.
    document.addEventListener('keydown', (event) => {
        if (event.ctrlKey || event.altKey || event.metaKey) return;
        if (!state) return;
        if (!state.rows.length) {
            if (event.key === 'Escape') cancel();
            else event.preventDefault();
            return;
        }
        const digit = /^([1-9])$/.exec(event.key);
        let handled = true;
        switch (event.key) {
            case 'Escape':
                cancel();
                break;
            case 'ArrowUp':
                setCurrent((state.current - 1 + state.rows.length) % state.rows.length);
                break;
            case 'ArrowDown':
                setCurrent((state.current + 1) % state.rows.length);
                break;
            case 'Enter':
            case ' ':
                activate(state.current);
                break;
            default:
                if (digit) {
                    const index = Number(digit[1]) - 1;
                    if (index < state.rows.length) {
                        setCurrent(index);
                        activate(index);
                    }
                } else {
                    handled = false;
                }
        }
        if (handled) event.preventDefault();
    });

    // Pointing at a row explains it without choosing it; only a click answers.
    $('content').addEventListener('mouseover', (event) => {
        const row = event.target.closest?.('.moverow');
        if (!row || state.done) return;
        setCurrent(state.rows.indexOf(row));
    });

    $('content').addEventListener('click', (event) => {
        const row = event.target.closest?.('.moverow');
        if (!row) return;
        activate(state.rows.indexOf(row));
    });

    $('confirm').addEventListener('click', confirmMoveset);
    $('cancel').addEventListener('click', cancel);
    $('close').addEventListener('click', cancel);

    // ---------------- the channel ----------------

    // The first question can arrive before the channel answers; hold it here.
    window.initializeMoves = (payload) => {
        if (bridge) render(payload);
        else queued = payload;
    };

    new QWebChannel(qt.webChannelTransport, (channel) => {
        bridge = channel.objects.moves;
        if (queued) {
            const payload = queued;
            queued = null;
            render(payload);
        }
    });
})();
