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

    const HEADINGS = ['Move', 'Type', 'Class', 'Power', 'Accuracy', 'PP'];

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

    function moveRow(move, pressed, isNew) {
        const row = el('button', {
            class: 'moverow',
            type: 'button',
            tabindex: '-1',
            'data-id': move.id,
            'data-new': isNew ? '1' : '0',
            'aria-label': `${move.n}, ${move.tn}, ${move.cat}, `
                + `Power ${move.power ?? '—'}, Accuracy ${move.acc ?? '—'}, PP ${move.pp ?? '—'}`,
        });
        if (pressed !== undefined) {
            row.setAttribute('aria-pressed', String(pressed));
            row.append(el('span', {class: 'px-notch px-check', 'aria-checked': String(pressed), 'aria-hidden': 'true'}));
        }
        row.append(el('span', {class: 'px-name'}, el('span', {class: 'label', text: move.n})),
            typeLabel(move), el('span', {class: 'cat', text: move.cat}),
            el('span', {class: 'number', text: move.power ?? '—'}),
            el('span', {class: 'number', text: move.acc ?? '—'}),
            el('span', {class: 'number pp', text: move.pp ?? '—'}));
        return row;
    }

    // Fleeing isn't a move; it keeps only its row, a little below the last one.
    function fleeRow(flee) {
        return el('button', {
            class: 'moverow extra',
            type: 'button',
            tabindex: '-1',
            'data-id': flee.id,
            'aria-label': flee.n,
        }, el('span', {class: 'px-name'}, el('span', {class: 'label', text: flee.n})));
    }

    // The column labels share the rows' grid, so each fact keeps its line.
    // The checklist's checkbox stands before the table, not in it.
    function buildHead(isMoveset) {
        const head = el('div', {class: 'head', 'aria-hidden': 'true'});
        if (isMoveset) head.append(el('span', {class: 'check-slot'}));
        for (const [index, name] of HEADINGS.entries()) {
            const cell = el('span', {text: name});
            if (index >= 3) cell.classList.add('number');
            if (index === 2) cell.classList.add('cat');
            if (index === 5) cell.classList.add('pp');
            head.append(cell);
        }
        return head;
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
            newCount: 0,
            current: 0,
            painted: false,
            done: false,
        };

        document.title = payload.title || 'Ankimon';
        document.body.classList.toggle('moveset', isMoveset);
        $('title').textContent = payload.title || '';
        $('close').textContent = labels.close || 'Close';
        // The checklist asks a question, so its answers stand at the bottom;
        // it has no second way out beside them.
        $('close').classList.toggle('hidden', isMoveset);
        $('lead').textContent = payload.lead || '';
        $('lead').classList.toggle('hidden', !payload.lead);
        $('head-row').replaceChildren(buildHead(isMoveset));

        const current = [];
        const offered = [];
        for (const move of payload.moves || []) {
            const row = moveRow(move, isMoveset ? true : undefined, false);
            current.push(row);
            state.rows.push(row);
            state.data.push(move);
            if (isMoveset) state.chosen.add(normalize(move.id));
        }
        if (payload.flee) {
            const row = fleeRow(payload.flee);
            current.push(row);
            state.rows.push(row);
            state.data.push(payload.flee);
        }
        for (const move of payload.new_moves || []) {
            const row = moveRow(move, false, true);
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
        // The cursor waits for the player: it shows where they point or steer,
        // and never sits on a row nobody has touched yet.
        setCurrent(0);
        if (state.rows.length) {
            $('help').textContent = state.data[0].desc || state.data[0].n;
        }
    }

    function setCurrent(index) {
        state.current = index;
        paint();
    }

    function paint() {
        for (const row of state.rows) row.classList.remove('current');
        if (state.painted && state.current >= 0 && state.current < state.rows.length) {
            const row = state.rows[state.current];
            row.classList.add('current');
            row.scrollIntoView({block: 'nearest'});
            $('help').textContent = state.data[state.current].desc || state.data[state.current].n;
        }
    }

    function refreshCount() {
        const count = state.chosen.size;
        $('counter').textContent =
            `${count}/${state.max} ${state.labels.counter || 'moves selected'}`;
        // Exactly four, like the games, and at least one of the new moves:
        // keeping only the old set is what "Keep current moves" is for.
        const complete = count === state.max;
        $('confirm').disabled = !(complete && state.newCount > 0);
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
            const check = row.querySelector('.px-check');
            if (check) check.setAttribute('aria-checked', String(pressed));
            const id = normalize(row.dataset.id);
            if (pressed) {
                state.chosen.add(id);
                if (row.dataset.new === '1') state.newCount += 1;
            } else {
                state.chosen.delete(id);
                if (row.dataset.new === '1') state.newCount -= 1;
            }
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

    // A focused action button answers itself: Enter and Space belong to it,
    // so keyboard-only players can Confirm, Keep current moves and Close.
    // Arrows and digits still steer the rows, and Escape still cancels.
    const onActionButton = (target) => Boolean(
        target.closest?.('#actions button, #close')
    );

    // The arrows work like a D-pad, digits pick a row, Enter works the current
    // one, and Escape keeps the moves the Pokémon already has. Ctrl/Alt/Meta
    // chords belong to Anki or another add-on; Shift stays, so AZERTY-style
    // layouts that reach their digit row with Shift can pick too.
    document.addEventListener('keydown', (event) => {
        if (event.ctrlKey || event.altKey || event.metaKey) return;
        if (!state) return;
        if (onActionButton(event.target)
            && (event.key === 'Enter' || event.key === ' ' || event.key === 'Tab')) {
            return;
        }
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
                state.painted = true;
                setCurrent((state.current - 1 + state.rows.length) % state.rows.length);
                break;
            case 'ArrowDown':
                state.painted = true;
                setCurrent((state.current + 1) % state.rows.length);
                break;
            case 'Enter':
            case ' ':
                state.painted = true;
                paint();
                activate(state.current);
                break;
            default:
                if (digit) {
                    const index = Number(digit[1]) - 1;
                    if (index < state.rows.length) activate(index);
                } else {
                    handled = false;
                }
        }
        if (handled) event.preventDefault();
    });

    // Pointing at a row explains it and puts the cursor on it while the
    // pointer stays; leaving the rows takes the cursor back off again.
    $('content').addEventListener('mouseover', (event) => {
        const row = event.target.closest?.('.moverow');
        if (!row || state.done) return;
        state.painted = true;
        setCurrent(state.rows.indexOf(row));
    });

    $('content').addEventListener('mouseleave', () => {
        if (!state || state.done) return;
        state.painted = false;
        setCurrent(0);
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
