/* The AnkiSync window. Python calls showStep() with one step and waits for one answer.
 *
 * A step has a title, a message and the options to choose from. With `back` the player can
 * return to the step before it. `step` names its layout:
 *   menu     rows beside the save. `toggle` is the index of the one that is a switch.
 *   words    the pairing words
 *   join     boxes to type them in
 *   compare  two or more saves in one table. The options stand under them.
 *   history  one row for each save, in pages, and the card shows the one under the cursor.
 *            `at` is the save to start with, if it isn't the first.
 *   ask      a question with its buttons at the foot
 */
(() => {
    'use strict';
    const page = document.getElementById('page');
    let bridge = null, step = null, shownAt = 0, answered = false, form = null, pointed = null, turn = null;

    const el = (tag, className = '', ...kids) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        node.append(...kids.flat(Infinity).filter(kid => kid !== null && kid !== undefined && kid !== false));
        return node;
    };

    /* ---- Answers ---- */

    // A step takes one answer. One that comes before the player can have read the step, such as
    // the second half of a double click, belongs to the step before it.
    const send = (method, ...value) => {
        if (answered || performance.now() - shownAt < 350) return;
        answered = true;
        bridge[method](...value);
    };
    const answer = index => send('answer', index);
    const cancel = () => send('cancel');
    const goBack = () => send('back');

    const button = (text, act, look = '') => {
        const node = el('button', `px-button ${look}`, text);
        node.type = 'button';
        node.dataset.nav = '';
        node.addEventListener('click', act);
        return node;
    };
    const link = (text, act) => { const node = button(text, act); node.className = 'px-link'; return node; };
    const row = (name, index) => {
        const button = el('button', 'px-name', name), node = el('div', 'px-row', button);
        button.dataset.nav = '';
        if (index === step.toggle) {
            const state = el('span', 'px-switch', el('span', '', step.on ? 'On' : 'Off'));
            state.setAttribute('aria-hidden', 'true');  // The name is the switch.
            for (const part of [state, button]) part.setAttribute('aria-checked', String(step.on));
            button.setAttribute('role', 'switch');
            node.append(state);
        } else node.append(el('i', 'px-arrow'));
        node.addEventListener('click', () => answer(index));
        return node;
    };

    /* ---- Saves ---- */

    const number = value => Number(value || 0).toLocaleString('en-US');
    const FACTS = {
        Trainer: { text: save => `${save.trainer} Lv ${number(save.level)}`, count: 'level', within: 'trainer' },
        'Main Pokémon': { text: save => save.main ? `${save.main} Lv ${save.main_level}` : 'None', count: 'main_level', within: 'main' },
        XP: { text: save => number(save.xp), count: 'xp' },
        Money: { text: save => `${number(save.cash)}¥`, count: 'cash' },
        Caught: { text: save => number(save.caught), count: 'caught' },
        Badges: { text: save => number(save.badges), count: 'badges' },
        Items: { text: save => number(save.items), count: 'items' },
        'Phone reviews': { text: save => save.pending ? `${number(save.pending)} waiting` : 'None' },
    };
    const CARD = ['Trainer', 'Caught', 'Badges', 'Money'];
    const PAGE = 4;  // Saves on one page of the history, which is then as high as the card

    // Only what differs. XP starts again at each level, so it counts within one level.
    const differences = saves => {
        const differs = name => saves.some(save => FACTS[name].text(save) !== FACTS[name].text(saves[0]));
        const names = Object.keys(FACTS).filter(name => differs(name) && (name !== 'XP' || !differs('Trainer')));
        return names.length ? names : ['Trainer', 'Main Pokémon', 'Caught'];
    };
    // "+3" for the side that has more. Levels only compare for the same trainer or Pokémon.
    const more = (name, own, other) => {
        const { count, within } = FACTS[name];
        return count && own[count] > other[count] && (!within || own[within] === other[within])
            && el('small', '', `+${number(own[count] - other[count])}`);
    };

    const mainName = save => el('span', '',
        save.main_shiny && el('span', 'sr-only', 'Shiny '), save.main_gift && el('span', 'sr-only', 'Gift '),
        el('span', [save.main_gift && 'px-gift', save.main_shiny && 'px-shiny'].filter(Boolean).join(' '), save.main || 'No Pokémon'));
    // The main Pokémon in a frame of its own. Sprites have uneven empty edges, so the visible part
    // is centered, and a large one is made to fit. main_box is that part, as x, y, width and
    // height from 0 to 1.
    const portrait = (save, wide, high) => {
        if (!save.main_sprite) return null;
        const img = el('img'), frame = el('span', 'portrait', img), [x, y, w, h] = save.main_box || [0, 0, 1, 1];
        const scale = Math.min(1, wide / (w * 96), high / (h * 96));
        frame.style.width = `${wide}px`;
        frame.style.height = `${high}px`;
        img.src = save.main_sprite;
        img.alt = '';
        img.draggable = false;
        img.style.transform = `scale(${scale}) translate(${Math.round((0.5 - x - w / 2) * 96)}px, ${Math.round((0.5 - y - h / 2) * 96)}px)`;
        img.onerror = () => frame.remove();
        return frame;
    };
    // "Yesterday, 21:12". The player picks a save by it, so it has the exact time.
    const when = ({ played }) => {
        if (!played) return '';
        const midnight = time => new Date(time).setHours(0, 0, 0, 0), days = Math.round((midnight(Date.now()) - midnight(played)) / 86400000);
        const day = days < 1 ? 'Today' : days === 1 ? 'Yesterday' : `${number(days)} days ago`;
        return `${day}, ${new Date(played).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`;
    };
    const cardParts = (save, title) => [
        el('h2', '', title),
        el('div', 'lead', portrait(save, 64, 60), el('div', '', mainName(save), el('span', '', save.main ? `Lv ${save.main_level}` : ''))),
        el('dl', '', CARD.map(name => el('div', '', el('dt', '', name), el('dd', '', FACTS[name].text(save))))),
    ];
    const card = (save, title) => save && el('section', 'card px-panel', cardParts(save, title));

    const compareSaves = () => {
        const { saves } = step, pair = saves.length === 2, names = differences(saves), cells = [];
        const pictures = saves.some(save => save.main_sprite), top = pictures ? 3 : 2, column = side => pair ? side * 2 + 1 : side + 2;
        const put = (node, row, at) => { node.style.gridArea = `${row} / ${at}`; cells.push(node); };
        const place = side => pair && !side ? 'left' : '';
        const fact = (name, save) => el('span', 'value', name === 'Main Pokémon' && save.main ? [mainName(save), ` Lv ${save.main_level}`] : FACTS[name].text(save));
        saves.forEach((save, side) => {
            const choose = button(step.options[side], () => {}), pick = el('div', 'pick px-notch', choose);
            choose.setAttribute('aria-label', `${step.options[side]}. ${step.names[side]}: ${names.map(name => `${name} ${fact(name, save).textContent}`).join(', ')}`);
            pick.style.gridColumn = column(side);
            pick.addEventListener('click', () => answer(side));
            cells.push(pick);
            put(el('b', place(side), step.names[side]), 1, column(side));
            if (pictures) put(el('span', `picture ${place(side)}`, portrait(save, 72, 56)), 2, column(side));
        });
        names.forEach((name, line) => {
            put(el('span', 'name', name), top + line, pair ? 2 : 1);
            saves.forEach((save, side) => put(el('span', `fact ${place(side)}`, fact(name, save), pair && more(name, save, saves[1 - side])), top + line, column(side)));
        });
        put(el('span', 'foot'), top + names.length, 1);
        const table = el('div', `saves px-panel start${pair ? ' pair' : ''}`, cells);
        table.style.gridTemplateColumns = pair ? 'minmax(0, 1fr) auto minmax(0, 1fr)' : `auto repeat(${saves.length}, minmax(0, 1fr))`;
        table.style.gridTemplateRows = `repeat(${top + names.length}, auto)`;
        return table;
    };

    /* ---- Typing the words ---- */

    // Python knows the word list. The button is ready once it has approved exactly what is there.
    const codeForm = action => {
        const fields = el('div', 'fields start'), fault = el('p', 'fault');
        const join = button(action, () => { if (good !== null && good === value()) send('answerCode', good); }, 'primary');
        let inputs = [], good = null, ticket = 0, ended = false;
        fault.setAttribute('role', 'status');
        const value = () => inputs.map(input => input.value.trim()).filter(Boolean).join(' ');

        const check = settled => {
            const text = value(), mine = ++ticket;
            if (good !== null && good === text) return;  // Leaving a box must not turn the button off under a click.
            good = null;
            join.disabled = true;
            fault.textContent = '';
            for (const input of inputs) input.removeAttribute('aria-invalid');
            if (!text) return;
            bridge.checkCode(text, result => {
                if (mine !== ticket) return;
                if (result.ok) { good = text; join.disabled = false; return; }
                const wrong = inputs.filter(input => input.value.trim())[result.word - 1];
                // A word that is still being typed is not wrong yet.
                if (wrong && (wrong !== document.activeElement || settled)) {
                    wrong.setAttribute('aria-invalid', 'true');
                    fault.textContent = `Check word ${inputs.indexOf(wrong) + 1}. It isn’t on the word list.`;
                } else if (!result.word && inputs.every(input => input.value.trim())) fault.textContent = result.message;
            });
        };
        const spread = (text, from) => {
            const words = text.toLowerCase().match(/\p{L}+/gu) || [];
            if (words.length < 2 || /\d/.test(text)) return false;
            if (words.length > inputs.length) draw(12);  // A pairing from before the six words
            if (words.length >= 6) from = 0;
            words.forEach((word, at) => { if (inputs[from + at]) inputs[from + at].value = word; });
            (inputs.find(input => !input.value) || inputs[inputs.length - 1]).focus();
            check(true);
            return true;
        };
        const draw = count => {
            inputs = Array.from({ length: count }, (_, index) => {
                const input = el('input', 'px-field');
                Object.assign(input, { type: 'text', spellcheck: false, autocomplete: 'off', autocapitalize: 'none' });
                input.setAttribute('aria-label', `Word ${index + 1}`);
                input.dataset.nav = '';
                input.addEventListener('input', () => { if (!/\S\s+\S/.test(input.value) || !spread(input.value, index)) check(); });
                input.addEventListener('blur', () => { if (input.value.trim()) check(true); });
                input.addEventListener('focus', () => { ended = false; });
                input.addEventListener('paste', event => { if (spread(event.clipboardData.getData('text'), index)) event.preventDefault(); });
                input.addEventListener('keydown', event => {
                    if (event.key === 'Tab' && !event.shiftKey && !inputs[index + 1] && input.value.trim()) {
                        ended = true;
                        if (join.disabled) { event.preventDefault(); check(true); }
                        return;
                    }
                    if (event.key !== 'Enter' && event.key !== ' ') return;
                    event.preventDefault();
                    if (!input.value.trim() || event.isComposing) return;
                    if (inputs[index + 1]) { inputs[index + 1].focus(); return; }
                    ended = true;
                    if (join.disabled) check(true);
                    else if (event.key === ' ') join.focus();
                    else if (!event.repeat) join.click();
                });
                return input;
            });
            fields.replaceChildren(...inputs.map((input, index) => {
                const label = el('label', '', input);
                label.dataset.number = index + 1;
                return label;
            }));
        };
        draw(6);
        join.disabled = true;
        form = {
            first: () => inputs.find(input => !input.value) || inputs[0],
            paste: text => spread(text, 0),
            // Who types on after the sixth word has the twelve of a pairing from before.
            typed(key) {
                if (key === 'Shift' || key === 'Tab') return;
                if (ended && key.length === 1 && key !== ' ' && inputs.length === 6) {
                    const words = inputs.map(input => input.value);
                    draw(12);
                    words.forEach((word, at) => { inputs[at].value = word; });
                    inputs[6].focus();
                }
                ended = false;
            },
        };
        return [fields, fault, el('div', 'buttons', join)];
    };

    /* ---- What a step looks like ---- */

    // A question has Cancel, which goes back too.
    const head = () => {
        const title = el('h1', step.tone === 'alarm' ? 'alarm' : '', step.title);
        if (!step.back || step.step === 'ask') return title;
        const arrow = el('button', 'back px-arrow previous');
        arrow.type = 'button';
        arrow.dataset.nav = '';
        arrow.setAttribute('aria-label', 'Back');
        arrow.addEventListener('click', goBack);
        return el('header', '', arrow, title);
    };
    const text = () => step.message.split('\n\n').filter(Boolean).map(part => el('p', 'text', part));
    const beside = (save, name, ...kids) => [card(save, name), el('section', step.step === 'ask' ? 'side question' : 'side', head(), kids)];
    const width = () => ({ join: 520, history: 700, compare: Math.max(600, (step.saves || []).length * 200 + 120) }[step.step] || (step.save ? 700 : 480));

    const layouts = {
        menu: () => beside(step.save, 'This computer', text(), el('div', 'rows start', step.options.map(row))),
        words() {
            const copy = button('Copy words', () => { bridge.copyCode(); copy.textContent = 'Copied'; });
            return beside(step.save, 'This computer',
                el('ol', `words${step.words.length > 6 ? ' many' : ''}`, step.words.map(word => el('li', '', word))), text(),
                el('div', 'buttons', copy, button(step.options[0], () => answer(0), 'primary')));
        },
        join: () => beside(null, '', text(), codeForm(step.options[0])),
        compare: () => beside(null, '', text(), compareSaves()),
        history() {
            const { saves, at: start = 0 } = step, extra = step.options[saves.length], pages = Math.ceil(saves.length / PAGE);
            let page = Math.floor(start / PAGE);
            const shown = card(saves[start], 'Earlier save'), rows = el('div', `rows start${pages > 1 ? ' paged' : ''}`);
            const show = save => shown.replaceChildren(...el('div', '', cardParts(save, 'Earlier save')).childNodes);
            const line = (save, index) => {
                const node = row(el('span', 'earlier', portrait(save, 46, 36), el('span', '', mainName(save), save.main && el('span', 'level', ` Lv ${save.main_level}`))), index);
                const facts = CARD.map(name => `${name} ${FACTS[name].text(save)}`).join(', ');
                node.firstChild.setAttribute('aria-label', `${node.textContent}. ${[when(save), facts].filter(Boolean).join('. ')}`);
                node.lastChild.before(el('span', 'when', when(save)));
                return node;
            };
            pointed = node => {
                const at = [...rows.children].indexOf(node);
                if (at >= 0) show(saves[page * PAGE + at]);
            };
            const arrow = (name, by, look = '') => {
                const node = el('button', `px-arrow ${look}`);
                node.type = 'button';
                node.dataset.nav = '';
                node.setAttribute('aria-label', name);
                node.addEventListener('click', () => turn(by));
                return node;
            };
            const newer = arrow('Newer saves', -1, 'previous'), older = arrow('Older saves', 1), count = el('span');
            count.setAttribute('role', 'status');
            const draw = () => {
                rows.replaceChildren(...saves.slice(page * PAGE, (page + 1) * PAGE).map((save, at) => line(save, page * PAGE + at)));
                count.textContent = `${page + 1} of ${pages}`;
                newer.setAttribute('aria-disabled', String(!page));
                older.setAttribute('aria-disabled', String(page === pages - 1));
            };
            turn = by => {
                if (!saves[(page + by) * PAGE]) return;
                const held = [...rows.children].indexOf(place(document.activeElement));
                page += by;
                draw();
                show(saves[page * PAGE]);
                // The cursor stays at its height.
                if (held >= 0) rows.children[Math.min(held, rows.children.length - 1)].querySelector('[data-nav]').focus();
            };
            draw();
            const foot = [extra && link(extra, () => answer(saves.length)), pages > 1 && el('div', 'pager px-stepper', newer, count, older)];
            return [shown, el('section', 'side', head(), text(), rows, foot.some(Boolean) && el('div', 'buttons', foot))];
        },
        ask() {
            const [action, extra] = step.options;
            return beside(step.save, step.name, text(), el('div', 'buttons',
                extra && link(extra, () => answer(1)), button(step.dismiss || 'Cancel', step.back ? goBack : cancel),
                action && button(action, () => answer(0), step.tone === 'danger' ? 'danger' : 'primary')));
        },
    };

    // The window follows the size of its content.
    const fit = () => { if (step) bridge.fit(width(), Math.ceil(page.getBoundingClientRect().height)); };
    new ResizeObserver(fit).observe(page);

    window.showStep = next => {
        // A switch in the menu brings the same step back. The cursor stays where it was.
        const same = !!step && step.step === 'menu' && next.step === 'menu' && step.title === next.title;
        const again = same ? [...page.querySelectorAll('[data-nav]')].indexOf(document.activeElement) : -1;
        step = next;
        answered = false;
        shownAt = same ? -Infinity : performance.now();
        form = pointed = turn = null;
        document.activeElement.blur();  // Enter must not go on to a button of the new step.
        touched = false;
        document.title = step.title;
        const parts = [layouts[step.step]()].flat(Infinity).filter(Boolean);
        page.className = parts.length > 1 ? '' : 'alone';
        page.replaceChildren(...parts);
        scrollTo(0, 0);
        if (again >= 0) { touched = true; page.querySelectorAll('[data-nav]')[again].focus(); }
        // Once the new size is drawn. A page can also be drawn at the same size again.
        requestAnimationFrame(() => requestAnimationFrame(fit));
    };

    /* ---- One cursor for the mouse and the keyboard ---- */

    // Qt focuses the first button when it opens the window. Typing the words would then press
    // it at the first space, so focus only counts once the player has done something.
    let touched = false;
    for (const type of ['keydown', 'mousedown', 'paste']) document.addEventListener(type, () => { touched = true; }, true);
    document.addEventListener('focusin', event => {
        if (touched) return;
        event.stopImmediatePropagation();
        event.target.blur();
    }, true);

    const place = node => node && node.closest('.px-row, .pick');
    const point = node => {
        const before = page.querySelector('.current');
        if (before === node) return;
        if (before) before.classList.remove('current');
        if (node) node.classList.add('current');
        if (pointed) pointed(node);
    };
    document.addEventListener('focusin', event => point(place(event.target)));
    document.addEventListener('pointermove', event => {
        const node = place(event.target), active = document.activeElement;
        if (!node || node === page.querySelector('.current')) return;
        if (active && !active.matches('.px-field')) active.blur();
        point(node);
    });
    // A side of the table is a tile, and its highlight goes with the mouse.
    document.addEventListener('pointerout', event => {
        const node = place(event.target);
        if (node && node.matches('.pick') && !node.contains(event.relatedTarget) && !node.contains(document.activeElement)) point(null);
    });

    // The nearest control in the direction of the arrow key
    const box = node => (place(node) || node).getBoundingClientRect();
    const reach = (from, key) => {
        const a = box(from), sideways = key === 'ArrowLeft' || key === 'ArrowRight', back = key === 'ArrowLeft' || key === 'ArrowUp';
        let best = null, least = Infinity;
        for (const node of page.querySelectorAll('[data-nav]')) {
            if (node === from || node.disabled || node.getAttribute('aria-disabled') === 'true') continue;
            const b = box(node);
            const [near, far, low, high, low2, high2] = sideways ? [a.left, a.right, a.top, a.bottom, b.top, b.bottom] : [a.top, a.bottom, a.left, a.right, b.left, b.right];
            const gap = back ? near - (sideways ? b.right : b.bottom) : (sideways ? b.left : b.top) - far;
            const apart = Math.max(0, low2 - high, low - high2);
            if (gap < -8 || (sideways && apart > 0)) continue;
            const score = gap + apart * 2 + Math.abs(low + high - low2 - high2) / 40;
            if (score < least) [best, least] = [node, score];
        }
        return best;
    };
    const first = () => {
        const current = page.querySelector('.current [data-nav]');
        return current || page.querySelector('.start [data-nav]') || page.querySelector('.buttons [data-nav]');
    };
    document.addEventListener('keydown', event => {
        if (!step || event.defaultPrevented || event.isComposing) return;
        const { key } = event, active = document.activeElement, lost = !active || active === document.body;
        // A held key must not run on into the next step.
        if (event.repeat && ['Escape', 'Enter', ' '].includes(key)) { event.preventDefault(); return; }
        if (key === 'Escape') { event.preventDefault(); if (step.back) goBack(); else bridge.cancel(); return; }
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        if (form) form.typed(key);
        if (/^Arrow/.test(key)) {
            if (active.matches('input')) {
                const { selectionStart: from, selectionEnd: to, value } = active;
                if ((key === 'ArrowLeft' && (from !== to || from > 0)) || (key === 'ArrowRight' && (from !== to || to < value.length))) return;
            }
            event.preventDefault();
            const line = active.closest('.px-row'), toggle = active.getAttribute('role') === 'switch';
            if (line && toggle && (key === 'ArrowLeft' || key === 'ArrowRight')) { if (step.on !== (key === 'ArrowRight')) active.click(); return; }
            // Left and right turn the page of a list.
            if (turn && (line || lost) && (key === 'ArrowLeft' || key === 'ArrowRight')) { turn(key === 'ArrowRight' ? 1 : -1); return; }
            const next = lost ? first() : reach(active, key);
            if (next) { next.focus(); next.scrollIntoView({ block: 'nearest' }); }
        } else if (lost && form && key.length === 1) form.first().focus();  // Typing works at once.
    });
    document.addEventListener('paste', event => {
        if (form && !event.defaultPrevented && form.paste(event.clipboardData.getData('text'))) event.preventDefault();
    });

    new QWebChannel(qt.webChannelTransport, channel => {
        bridge = channel.objects.sync;
        bridge.ready();
    });
})();
