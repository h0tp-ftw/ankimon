// The cursor, the dialogue box and pop-ups, shared by mobile.html and history.html.
//
// Anything with data-help="sentence|detail" is explained in the dialogue box
// while the player points at it, or data-off while it is disabled. A sentence with a
// Pokémon's name can be a list of text and elements in the property `sentence`, with
// data-help="|detail". Otherwise the box shows the page's own message.
const Menu = (() => {
    'use strict';

    // The title menu has a cursor of its own (nav-switcher.js).
    const STOPS = ':is(.px-name, .px-button, .px-nav, .px-tile):not(#nav-switcher *)';
    const REGIONS = '.sidebar, .top-bar, .content-scroll, #commands';
    const ARROWS = {ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0]};

    const byId = id => document.getElementById(id);
    const isShown = element => element.isConnected && element.getClientRects().length > 0
        && getComputedStyle(element).visibility !== 'hidden';

    let message = {text: '', detail: '', icon: ''};
    let explained = null;
    let explaining = true;
    let usingKeys = false;

    function setIcon(name) {
        const image = byId('dialogue').querySelector('img');
        image.onerror = () => image.classList.add('hidden');
        image.classList.toggle('hidden', !name);
        if (name) image.src = `../user_files/sprites/items/${name}.png`;
    }

    function paint({text, detail = '', icon = ''}) {
        byId('narration-text').replaceChildren(...[text].flat());
        byId('narration-detail').textContent = detail;
        setIcon(icon);
    }

    // The page's own message. It waits while the player reads about something.
    function say(text, detail, icon) {
        explaining = true;
        message = {text, detail, icon};
        if (explained && isShown(explained)) return;
        explained = null;
        paint(message);
    }

    // During a battle the box belongs to the battle. `html` must be escaped.
    function narrate(html, detail = '') {
        explaining = false;
        explained = null;
        setIcon('');
        byId('narration-text').innerHTML = html;
        byId('narration-detail').textContent = detail;
    }

    // The cursor marks what the dialogue box explains, read-only rows included. It
    // stays where it is until the player reaches something else.
    function point(target) {
        const row = target.closest('.px-row, .command');
        const button = row?.querySelector('.px-name');
        const lit = button && !button.disabled ? row : null;
        if (lit || target.closest(STOPS)) {
            const previous = document.querySelector('.current:not(#nav-switcher *)');
            if (previous !== lit) previous?.classList.remove('current');
            lit?.classList.add('current');
        }
        const source = target.closest('[data-help]') || row?.querySelector('[data-help]');
        if (!explaining || !source || source === explained) return;
        explained = source;
        const {help, off} = source.dataset;
        const refused = source.disabled && off;
        const [text, detail] = (refused || help).split('|');
        paint({text: refused ? text : source.sentence || text, detail, icon: source.dataset.icon || message.icon});
    }

    // After an action, its result matters more than what the player points at.
    function forget() {
        explained = null;
    }

    // Read again after the page changed the explanation of the current item.
    function refresh() {
        const source = explained;
        explained = null;
        if (source && isShown(source)) point(source);
        else if (explaining) paint(message);
    }

    // --- Keyboard: the arrow keys go to the closest thing in that direction ---

    const openDialog = () => Array.from(document.querySelectorAll('dialog[open]')).pop();

    function stops(root) {
        return Array.from(root.querySelectorAll(STOPS)).filter(stop => !stop.disabled && isShown(stop));
    }

    function closest(from, [dx, dy], choices) {
        const a = from.getBoundingClientRect();
        const region = from.closest(REGIONS);
        let best = null;
        let lowest = Infinity;
        for (const stop of choices) {
            const b = stop.getBoundingClientRect();
            const ahead = dx ? (dx > 0 ? b.left - a.right : a.left - b.right)
                : (dy > 0 ? b.top - a.bottom : a.top - b.bottom);
            if (stop === from || ahead < -4) continue;
            const aside = dx ? Math.max(b.top - a.bottom, a.top - b.bottom, 0)
                : Math.max(b.left - a.right, a.left - b.right, 0);
            // Finish one part of the screen before moving on to the next.
            const cost = ahead + 3 * aside + (stop.closest(REGIONS) === region ? 0 : 1e5);
            if (cost < lowest) [best, lowest] = [stop, cost];
        }
        return best;
    }

    function scrollOn(list, dy) {
        const before = list.scrollTop;
        list.scrollBy(0, dy * 90);
        return list.scrollTop !== before;
    }

    function move(arrow) {
        const dialog = openDialog();
        const choices = stops(dialog || document);
        const active = document.activeElement;
        const caught = dialog?.querySelector('.scroll-list');
        if (arrow[1] && caught && active === caught && scrollOn(caught, arrow[1])) return;
        const from = [active, document.querySelector('.current .px-name')].find(stop => choices.includes(stop));
        if (!from || (dialog && !dialog.contains(from))) {
            const menu = dialog || byId('commands');
            return place(choices.find(stop => menu?.contains(stop))
                || choices.find(stop => stop.closest('.content-scroll'))
                || choices.find(stop => stop.closest('main')) || choices[0]);
        }
        // Left and right change a setting: a switch moves with the key.
        const row = arrow[0] && from.closest('.px-row');
        const toggle = row && row.querySelector('.px-switch');
        const control = toggle || (row && row.querySelector(arrow[0] > 0 ? '.next' : '.previous'));
        if (control) {
            if (!toggle || (toggle.getAttribute('aria-checked') === 'true') !== arrow[0] > 0) control.click();
            return;
        }
        const next = closest(from, arrow, choices);
        const list = dialog ? caught : from.closest('.content-scroll');
        const leaves = !next || (!dialog && !list?.contains(next));
        if (arrow[1] && list && leaves && scrollOn(list, arrow[1])) return;
        place(next);
    }

    function place(stop) {
        if (!stop) return;
        stop.focus({preventScroll: true});
        stop.scrollIntoView({block: 'nearest'});
    }

    // Hand the cursor to a command that just appeared, if the keyboard is in use
    // and its last command went away. Never take it off one that still works.
    function follow(button) {
        const active = document.activeElement;
        const lost = active === document.body || active.disabled || !isShown(active);
        if (usingKeys && !openDialog() && lost) button.focus();
    }

    document.addEventListener('keydown', event => {
        usingKeys = true;
        if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
        if (!byId('nav-menu').classList.contains('hidden') || event.target.matches?.('select')) return;
        const dialog = openDialog();
        if (event.key === 'Escape' && dialog) {
            event.preventDefault();
            dialog.onDismiss?.();
        } else if (event.repeat && (event.key === 'Enter' || event.key === ' ')) {
            event.preventDefault();  // Holding Enter must not play battles by itself.
        } else if (ARROWS[event.key]) {
            event.preventDefault();
            move(ARROWS[event.key]);
        }
    });
    document.addEventListener('focusin', event => point(event.target));
    document.addEventListener('pointerdown', () => { usingKeys = false; });
    document.addEventListener('pointermove', event => {
        if (event.pointerType !== 'mouse' || event.buttons) return;
        point(event.target);
        // Enter must work the item under the cursor, so the focus goes with it.
        const row = event.target.closest('.px-row, .command');
        const stop = event.target.closest(STOPS) || row?.querySelector('.px-name');
        const active = document.activeElement;
        // The title keeps the focus after its menu closes, until the mouse is back on the page.
        const moves = active.matches(STOPS) || active.id === 'nav-trigger';
        if (stop && stop !== active && !stop.disabled && moves) stop.focus({preventScroll: true});
    });

    // --- Pop-ups ---

    function show(dialog, onDismiss = null) {
        dialog.onDismiss = onDismiss;
        dialog.oncancel = event => {
            event.preventDefault();
            onDismiss?.();
        };
        if (dialog.open) return;
        // The newest pop-up is on top. Keep the page in the same order, because the
        // stylesheet hides every pop-up that has a later one after it.
        document.body.append(dialog);
        dialog.showModal();
    }

    // Returns a function that closes the pop-up without an answer.
    function popUp({kind, title, text, note, choices, onDismiss}) {
        const make = (tag, className, content, parent) => {
            const element = document.createElement(tag);
            element.className = className;
            element.textContent = content;
            parent.append(element);
            return element;
        };
        const dialog = make('dialog', 'modal-overlay', '', document.body);
        dialog.dataset.kind = kind;
        dialog.setAttribute('aria-label', title);
        const box = make('div', 'px-box modal', '', dialog);
        make('h3', '', title, box);
        make('p', '', text, box).id = 'pop-up-text';
        if (note) make('p', 'note', note, box).id = 'pop-up-note';
        dialog.setAttribute('aria-describedby', 'pop-up-text pop-up-note');
        const foot = make('div', 'modal-foot', '', box);
        const close = () => {
            if (!dialog.isConnected) return;
            dialog.close();
            dialog.remove();
        };
        const dismiss = () => {
            close();
            onDismiss?.();
        };
        for (const [label, act] of choices) {
            const button = make('button', 'px-button' + (act ? ' primary' : ''), label, foot);
            button.onclick = act ? () => { close(); act(); } : dismiss;
        }
        dialog.onclick = event => { if (event.target === dialog) dismiss(); };
        show(dialog, dismiss);
        return close;
    }

    // Cancel comes first, so it has the cursor when the pop-up opens.
    const confirm = ({title, text, note, action, onConfirm, onCancel}) =>
        popUp({kind: 'confirm', title, text, note, choices: [['Cancel'], [action, onConfirm]], onDismiss: onCancel});
    const alert = (title, text, onDismiss) => popUp({kind: 'alert', title, text, choices: [['OK']], onDismiss});

    // A name in a read-only row is read out together with its value.
    document.querySelectorAll('span.px-name').forEach((name, i) => {
        const value = name.parentElement.querySelector('.value');
        if (!value) return;
        name.id = `row-${i}`;
        name.setAttribute('role', 'group');
        name.setAttribute('aria-labelledby', `row-${i} ${value.id}`);
    });

    return {say, narrate, forget, refresh, follow, show, confirm, alert};
})();
