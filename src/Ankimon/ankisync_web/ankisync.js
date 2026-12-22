/* AnkiSync pop-up. Python calls showStep() with one step and waits for one answer.
 *
 * The top of the window always shows two computers and the cable between them. While
 * pairing, the cable carries the five stops of the trip and the computer to use lights
 * up. In every other step it shows how the two games stand: linked, newer, out of sync.
 */
(() => {
    'use strict';
    const $ = id => document.getElementById(id);
    const link = $('link'), content = $('content');
    const ITEMS = '../user_files/sprites/items/';
    const PLACES = '.px-row:not(.fixed), .save-pick';  // Where the gold cursor can be
    let bridge = null, rest = null, step = null, trip = null, picked = -1;

    /* ---- Small helpers ---- */

    const el = (tag, className = '', ...kids) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        node.append(...kids.filter(kid => kid !== null && kid !== undefined));
        return node;
    };
    const picture = (src, className = '') => {
        const img = el('img', className);
        img.src = src;
        img.alt = '';
        img.draggable = false;
        img.onerror = () => img.remove();
        return img;
    };
    // Sprites have uneven empty edges. main_box is the visible part (x, y, width and height, from
    // 0 to 1), so that the Pokémon itself is centered and a very large one still fits.
    const pokemon = save => {
        const img = picture(save.main_sprite || '../addon_files/pokeball.png', save.main_sprite ? 'pokemon' : '');
        const [x, y, w, h] = save.main_box || [0, 0, 1, 1];
        if (save.main_box) img.style.transform = `scale(${Math.min(1, 0.84 / h, 1 / w)}) translate(${(0.5 - x - w / 2) * 100}%, ${(0.5 - y - h / 2) * 100}%)`;
        return img;
    };
    const mainText = save => save.main ? `${save.main} Lv ${save.main_level}` : 'None';
    const number = value => Number(value || 0).toLocaleString('en-US');
    const money = value => '¥' + number(value);

    // Unchanged text stays as it is, so that a screen reader doesn't say it again.
    const put = (node, ...kids) => {
        const next = node.cloneNode(false);
        next.append(...kids);
        if (!next.isEqualNode(node)) node.replaceChildren(...next.childNodes);
    };
    const say = (help, detail = '', { icon } = {}) => {
        put($('help'), help || '');
        put($('detail'), ...[].concat(detail || ''));
        if (icon) $('help-icon').src = `${ITEMS}${icon}.png`;
    };
    // The thing to do now, with what follows below it. The numbers are the stops on the cable.
    const sayStops = (texts, at) => {
        const line = (text, index) => { const node = el('span', 'stop', text); node.dataset.stop = index + 1; return node; };
        const [now, ...next] = texts.map(line).slice(at);
        say(now, next, { icon: 'destiny-knot' });
    };

    /* ---- What a step looks like ---- */

    // The trip between two computers. "here" is the computer that shows this window.
    const SHARE = [['Type words', 'there'], ['Sync now', 'here'], ['Apply code', 'there'], ['Choose a game', 'there'], ['Restart Anki', 'there']];
    const JOIN = [['Type words', 'here'], ['Sync', 'there'], ['Apply code', 'here'], ['Choose a game', 'here'], ['Restart Anki', 'here']];

    // The other half of the three steps that the first computer shows with its words. They say
    // the same as the message of the join step, split by the computer to do it on.
    const joinSteps = older => [
        `Type the ${older ? 'older code' : 'six words'} from the first computer. To see ${older ? 'it' : 'them'}, open AnkiSync there.`,
        'On the first computer, click Sync now, wait for media to finish, then quit Anki.',
        'Click Apply code here. It syncs this computer, then you compare both games.',
    ];

    // How the two games stand, by the reason for a comparison.
    const REASONS = {
        first: { icon: 'up-grade', there: 'Other computer' },
        conflict: { icon: 'red-card', there: 'Other computer', state: 'cut', plate: 'OUT OF SYNC' },
        overlap: { icon: 'cell-battery', there: 'Other computer', plate: 'Phone reviews' },
        incoming: { icon: 'up-grade', there: 'Other computer', flow: 'in' },
        unpublished: { icon: 'repeat-ball', there: 'Last shared save', flow: 'out' },
        missing: { icon: 'wide-lens', there: 'No shared save', state: 'loose' },
    };
    const MENU_ICONS = ['wide-lens', 'timer-ball', 'destiny-knot', 'magnet', 'eject-button'];

    // Everything a player compares. `count` gives the difference between two saves.
    const facts = save => [
        { name: 'Trainer', text: save.trainer },
        { name: 'Level', text: number(save.level), count: save.level },
        { name: 'XP', text: number(save.xp), count: save.xp, within: save.level },
        { name: 'Main Pokémon', text: mainText(save), count: save.main_level, within: save.main },
        { name: 'Caught', text: number(save.caught), count: save.caught },
        { name: 'Badges', text: number(save.badges), count: save.badges },
        { name: 'Items', text: number(save.items), count: save.items },
        { name: 'Money', text: money(save.cash), count: save.cash, show: money },
        { name: 'Phone reviews', text: save.pending ? `${number(save.pending)} waiting` : 'None', count: save.pending },
    ];
    // "+3" on the side that has more. XP only compares within one level, and levels within one Pokémon.
    const more = (fact, other) => other && fact.count > other.count && fact.within === other.within
        ? `+${(fact.show || number)(fact.count - other.count)}` : '';
    const describe = (name, save) => `${name}: ${facts(save).map(fact => `${fact.name} ${fact.text}`).join(', ')}`;

    /* ---- The two computers and their cable ---- */

    const svg = (tag, attributes) => {
        const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
        for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
        return node;
    };

    // Electricity: a jagged line in two shapes that take turns, so that it crackles on its way.
    // No two bolts are the same, as in the reviewer's banner.
    const dice = (low, high) => low + Math.floor(Math.random() * (high - low + 1));
    const jagged = columns => {
        const line = [];
        for (let y = 0, side = dice(0, 1) ? 1 : -1; line.length < columns; side = -side) {
            const turn = side * dice(2, 5), steps = dice(2, 4), from = y;
            for (let i = 1; i <= steps; i++) line.push(Math.round(from + (turn - from) * i / steps));
            y = turn;
        }
        return line.slice(0, columns);
    };
    const bolt = () => {
        const art = svg('svg', { 'shape-rendering': 'crispEdges', 'aria-hidden': 'true' });
        const strike = () => {
            const columns = dice(17, 29);
            art.setAttribute('viewBox', `0 0 ${columns} 13`);
            art.style.setProperty('--columns', columns);
            art.replaceChildren(...[0, 1].map(() => {
                let before = 6;
                return svg('path', { d: jagged(columns).map((offset, x) => {
                    const y = 6 + offset, top = Math.min(y, before), high = Math.abs(y - before) + 2;
                    before = y;
                    return `M${x} ${top}h1v${high}h-1z`;
                }).join('') });
            }));
        };
        // It rests out of sight at the end of a round, and leaves the computer as a new bolt.
        art.addEventListener('animationiteration', event => { if (event.target === art) strike(); });
        strike();
        return art;
    };

    // A computer in art pixels, 34 wide. `extra` makes it taller, so that a Pokémon fits on its screen.
    const drawing = (extra, glyph) => {
        const art = svg('svg', { viewBox: `0 0 34 ${29 + extra}`, 'shape-rendering': 'crispEdges', 'aria-hidden': 'true' });
        for (const [ink, d] of [
            ['frame', `M2 0h30v1h1v1h1v${21 + extra}h-1v1h-1v1H20v2h5v2H9v-2h5v-2H2v-1H1v-1H0V2h1V1h1z`],
            ['case', `M2 1h30v1h1v${21 + extra}h-1v1H2v-1H1V2h1zM15 ${25 + extra}h4v2h-4z`],
            ['bezel', `M3 3h28v${18 + extra}H3z`],
            ['face', `M4 4h26v${16 + extra}H4z`],
            ['light', `M28 ${22 + extra}h2v1h-2z`],
            ['light', { on: 'M7 7h2v2H7zM11 7h13v2H11zM11 11h9v2h-9zM11 15h11v2H11z', off: `M12 ${11 + extra / 2 | 0}h10v2H12z` }[glyph] || ''],
        ]) art.append(svg('path', { class: `ink-${ink}`, d }));
        return art;
    };

    const computer = (side, { name, note, save, screen, now, empty }, size) => {
        const view = el('div', 'link-screen', drawing(size === 'save' ? 5 : 0, save || screen ? '' : empty ? 'off' : 'on'));
        if (save) view.append(el('div', 'link-face', pokemon(save), el('span', '', save.main ? `Lv ${save.main_level}` : '')));
        else if (screen) view.append(el('div', 'link-face', el('b', '', screen)));
        const end = el('div', `link-end ${side}`, view, el('div', 'link-label', el('p', 'link-name', name), el('p', 'link-note', note || '')));
        end.classList.toggle('now', !!now);
        end.classList.toggle('empty', !!empty);
        return end;
    };

    const cable = ({ stops, at, state = '', flow = '', plate = '' }) => {
        const cord = el('div', 'link-cable');
        if (stops) {
            cord.classList.add('trip-line');
            if (at < 0) cord.classList.add('loose');
            cord.style.setProperty('--done', `${at < 0 ? 0 : (at + 0.5) * 100 / stops.length}%`);
            cord.append(el('ol', 'link-stops', ...stops.map(([name, side], index) => {
                const stop = el('li', index < at ? 'done' : '', el('b', 'px-notch', index < at ? '' : String(index + 1)), el('span', '', name), el('small', '', side));
                if (index === at) stop.setAttribute('aria-current', 'step');
                return stop;
            })));
            return cord;
        }
        if (state) cord.classList.add(state);
        if (flow) cord.classList.add('flow', flow);
        const arrows = () => el('div', 'link-arrows', el('i'), el('i'), el('i'));
        if (state === 'cut') {
            // Each half of the cable ends at the message.
            const half = side => el('div', `link-half ${side}`, bolt());
            cord.append(half('left'), el('strong', 'link-plate px-notch', plate), half('right'));
            return cord;
        }
        // A Poké Ball stands for the game on the cable. Without pictures, the word does.
        const middle = plate ? el('strong', 'link-plate px-notch', plate) : el('strong', 'link-ball', picture('../addon_files/pokeball.png'), el('span', 'link-plate px-notch', 'Anki'));
        cord.append(...(flow ? [arrows(), middle, arrows()] : [middle]));
        return cord;
    };

    // `size` is trip (small), list (one line above many saves), save (facts below the cable)
    // or scene (nothing else to show).
    const drawLink = (size, here, there, line) => {
        // In a comparison, a lit computer means the chosen game instead.
        if (step.step !== 'compare' && size === 'trip' && line.stops && line.at >= 0) {
            const side = line.stops[line.at][1];
            const next = (line.stops.slice(line.at).find(stop => stop[1] !== side) || [])[1];
            for (const [name, end] of [['here', here], ['there', there]]) {
                end.now = name === side;
                end.note = end.note || (name === side ? 'Now' : name === next ? 'Next' : '');
            }
        }
        link.className = `link ${size} ${line.state || ''}`;
        link.replaceChildren(cable(line), computer('here', { name: 'This computer', ...here }, size), computer('there', { name: 'Other computer', ...there }, size));
        link.classList.toggle('plain', !here.note && !there.note);
        document.body.dataset.size = size;
    };

    /* ---- Rows and saves ---- */

    const row = (index, name, control, help, icon) => {
        const button = el('button', 'px-name', name);
        button.dataset.nav = '';
        const line = el('div', 'px-row', button, control);
        line.addEventListener('click', () => answer(index));
        line.explain = () => say(help, '', { icon });
        return line;
    };
    const opens = text => el('span', 'opens', text || '', el('i', 'px-arrow'));

    // One save against this computer's. Without a second save, only its own facts.
    const drawFacts = (mine, theirs) => {
        const left = mine && facts(mine), right = theirs && facts(theirs);
        (left || right).forEach((fact, index) => {
            const a = left && left[index], b = right && right[index];
            const same = a && b && a.text === b.text;
            const value = (own, other, side) => el('span', side, ...(own ? [el('small', '', more(own, other)), el('b', '', own.text)] : []));
            const cells = [value(a, b, 'mine'), el('span', 'fact-name', fact.name), value(b, a, 'theirs')];
            if (!right) cells.unshift(cells.splice(1, 1)[0]);  // Read "Level 11", not "11 Level". The grid keeps its places.
            for (const cell of cells) cell.style.gridRow = index + 2;
            link.append(el('div', `fact${same ? ' same' : ''}${index ? '' : ' trainer'}`, ...cells));
        });
    };

    // "Pick" turns into "Picked", like the word beside a switch. The whole place around it works.
    const pickButton = text => {
        const node = el('span', 'pick px-button', text);
        node.dataset.text = text;
        return node;
    };
    const asRadio = (button, index) => {
        button.dataset.nav = '';
        button.dataset.index = index;
        button.setAttribute('role', 'radio');
        button.setAttribute('aria-checked', 'false');
        return button;
    };
    const choice = (side, index, summary) => {
        const button = asRadio(el('button', `save-pick ${side}`, el('span', 'px-name', pickButton('Pick this game'))), index);
        button.setAttribute('aria-label', `Pick this game. ${summary}`);
        button.addEventListener('click', () => pick(index));
        return button;
    };

    const pick = index => {
        const own = index === step.saves.length;
        picked = index;
        for (const radio of document.querySelectorAll('[role="radio"]')) {
            const on = Number(radio.dataset.index) === index, place = radio.closest(PLACES), mark = place.querySelector('.pick');
            radio.setAttribute('aria-checked', String(on));
            place.classList.toggle('picked', on);
            mark.textContent = on ? 'Picked' : mark.dataset.text;
        }
        // The computer of the chosen game lights up. With several saves, its screen shows the chosen one.
        if (step.saves.length > 1) drawTableLink();
        else for (const side of ['here', 'there']) link.querySelector(`.link-end.${side}`).classList.toggle('now', own === (side === 'here'));
        document.body.dataset.pick = own ? 'here' : 'there';
        $('main').disabled = false;
        $('main').textContent = own ? keepLabel() : 'Use this game';
    };
    const keepLabel = () => step.reason === 'missing' ? 'Share this game' : 'Keep this game';

    // Several saves: one row each, with this computer's game on top.
    const saveTable = ({ radios }) => {
        const table = el('div', `saves${radios ? ' picks' : ''}${step.saves.length < 3 ? ' few' : ''}`);
        const mine = facts(step.local);
        const names = ['Level', 'Money', 'Caught', 'Badges', 'Items', 'Phone reviews'];
        table.append(el('div', 'save-head', el('span'), ...names.map(name => el('span', '', name)), el('span')));
        const add = (save, index, title, note) => {
            const own = facts(save), base = save === step.local ? null : mine;
            const cell = (name, at, under) => {
                const differs = base && (own[at].text !== base[at].text || (at === 1 && own[2].text !== base[2].text));
                const box = el('span', differs ? 'differs' : '', el('b', '', at === 8 ? number(save.pending) : own[at].text), el('small', '', under || more(own[at], base && base[at])));
                box.dataset.name = name;
                return box;
            };
            const button = el(index === null ? 'span' : 'button', 'px-name', title);
            const line = el('div', 'px-row save-row',
                el('div', 'save-who', pokemon(save), el('div', '', button, el('p', '', note))),
                cell('Level', 1, `${number(save.xp)} XP`), cell('Money', 7), cell('Caught', 4), cell('Badges', 5), cell('Items', 6), cell('Phone reviews', 8),
                radios ? pickButton('Pick') : el('i', index === null ? '' : 'px-arrow'));
            if (index !== null) {
                button.dataset.nav = '';
                button.setAttribute('aria-label', describe(title, save));
                if (radios) asRadio(button, index);
                line.addEventListener('click', () => radios ? pick(index) : answer(index));
            } else line.classList.add('fixed');
            table.append(line);
        };
        add(step.local, radios ? step.saves.length : null, 'This computer', `${step.local.trainer} · ${mainText(step.local)}`);
        step.saves.forEach((save, index) => add(save, index, mainText(save), `${save.trainer} · ${save.id}`));
        if (radios) { table.setAttribute('role', 'radiogroup'); table.setAttribute('aria-label', step.title); }
        return table;
    };

    // Above several saves, the picture is one line high, so that the saves get the space.
    // Only the pairing trip keeps its taller cable, because its stops have names.
    const drawTableLink = () => {
        const reason = step.step === 'history' ? {} : REASONS[step.reason] || REASONS.first;
        const line = step.reason === 'first' ? { stops: trip, at: 3 } : reason;
        const { local, saves } = step, other = saves[picked];
        const rest = step.step === 'history' ? { name: 'Other computers' } : { name: `${saves.length} other saves`, screen: `×${saves.length}` };
        drawLink(line.stops ? 'trip' : 'list',
            { save: local, note: local.base ? `from ${local.base}` : '', now: picked === saves.length },
            other ? { name: reason.there, save: other, note: other.id, now: true } : rest, line);
    };

    /* ---- Steps ---- */

    const screens = {
        setup() {
            const preview = [SHARE, JOIN];
            // The privacy notes stay below every sentence, so they can't be missed before a choice.
            const notes = () => step.notes.map(text => el('span', 'point', text));
            rest = () => { drawLink('trip', {}, {}, { state: 'loose' }); say(step.message, notes(), { icon: 'up-grade' }); };
            content.append(...step.options.map((name, index) => {
                const line = row(index, name, opens(['Get six words', 'Type six words'][index]));
                // Show the trip that this choice starts. Nothing is lit, because nothing has begun.
                line.explain = () => {
                    say(step.help[index], notes(), { icon: ['destiny-knot', 'up-grade'][index] });
                    drawLink('trip', {}, {}, { stops: preview[index], at: -1 });
                };
                return line;
            }));
            rest();
        },

        code() {
            trip = SHARE;
            drawLink('trip', {}, {}, { stops: trip, at: 0 });
            const words = el('ol', 'words', ...step.words.map(word => el('li', 'px-notch', el('b', '', word))));
            words.classList.toggle('many', step.words.length > 6);
            const heading = el('h2', 'px-heading', step.message.replace(/\.$/, ''));
            heading.setAttribute('aria-live', 'polite');
            content.append(heading, words);
            button('extra', 'Copy words', () => {
                bridge.copyCode();
                $('extra').textContent = 'Copied';
                heading.textContent = `Copied. ${step.message.replace(/\.$/, '')}`;
            });
            button('main', step.options[0], () => answer(0));
            sayStops(step.steps, 0);
        },

        join() {
            trip = JOIN;
            drawCodeForm();
        },

        compare() {
            const reason = REASONS[step.reason] || REASONS.first;
            const { local, saves } = step, keep = saves.length;
            const line = { ...reason };
            if (step.reason === 'first') Object.assign(line, { stops: trip = JOIN, at: 3 });
            if (saves.length > 1) {
                drawTableLink();
                content.append(saveTable({ radios: true }));
            } else {
                const save = saves[0], here = { save: local, note: local.base ? `from ${local.base}` : '' };
                drawLink('save', here, { name: reason.there, save, note: save ? save.id : '', empty: !save }, line);
                drawFacts(local, save);
                link.setAttribute('role', 'radiogroup');
                link.append(choice('here', keep, describe('This computer', local)));
                if (save) link.append(choice('there', 0, describe(reason.there, save)));
            }
            button('main', 'Pick a game', () => answer(picked), true);
            say(step.message, step.detail, { icon: reason.icon });
        },

        history() {
            drawTableLink();
            content.append(saveTable({ radios: false }));
            if (step.archive) button('extra', step.options[step.saves.length], () => answer(step.saves.length));
            say(step.message, step.detail, { icon: 'timer-ball' });
        },

        confirm() {
            oneSave(step.save, 3);
            button('main', step.options[0], () => answer(0));
            say(step.message, step.detail, { icon: step.save.local ? 'repeat-ball' : 'up-grade' });
        },

        ready() {
            oneSave(step.save, 4);
            content.append(filePath('Recovery copy'));
            button('main', step.options[0], () => answer(0));
            say(step.message, step.detail, { icon: 'timer-ball' });
        },

        menu() {
            drawLink('trip', {}, {}, { flow: step.automatic ? 'load' : '' });
            content.append(...step.options.map((name, index) => {
                let control = opens(), help = step.help[index];
                if (index === 3) {
                    control = el('span', 'px-switch', el('span', '', step.automatic ? 'On' : 'Off'));
                    control.setAttribute('aria-checked', String(step.automatic));
                    control.setAttribute('aria-hidden', 'true');  // The row's button is the switch.
                    if (!step.automatic) help = step.help_off;
                }
                const line = row(index, name, control, help, MENU_ICONS[index]);
                if (index === 3) {
                    line.toggle = step.automatic;
                    line.firstChild.setAttribute('role', 'switch');
                    line.firstChild.setAttribute('aria-checked', String(step.automatic));
                }
                return line;
            }));
            rest = () => say(step.message, '', { icon: 'up-grade' });
            rest();
        },

        ask() {
            const danger = step.tone === 'danger';
            // Another screen can ask something that has nothing to do with two computers.
            link.hidden = !!step.compact;
            if (step.compact) document.body.dataset.size = 'none';
            else drawLink('scene', {}, {}, { state: danger ? 'unplug' : '' });
            if (step.path) content.append(filePath('Folder on this computer'));
            button('main', step.options[0], () => answer(0));
            $('main').classList.toggle('danger', danger);
            say(step.message, step.detail, { icon: danger ? 'eject-button' : 'timer-ball' });
        },

        notice() {
            const danger = step.tone === 'danger';
            if (step.save) oneSave(step.save, -1);
            else drawLink('scene', {}, {}, { state: danger ? 'cut' : '', plate: danger ? 'Stopped' : '' });
            if (danger) link.classList.add('calm');
            say(step.message, step.detail, { icon: danger ? 'red-card' : 'up-grade' });
        },
    };

    const filePath = name => el('div', 'path', el('h2', 'px-heading', name), el('p', '', step.path));

    // One save on its own: it travels to this computer, or out to the others.
    const oneSave = (save, at) => {
        const line = save.local ? { flow: at < 0 ? '' : 'out' } : trip && at >= 0 ? { stops: trip, at } : { flow: 'in' };
        const shared = { name: trip && !save.local ? 'Other computer' : 'Shared save', save, note: save.id, now: true };
        if (save.local) drawLink('save', { save, now: at >= 0 }, { name: 'Other computers' }, line);
        else drawLink('save', {}, shared, line);
        link.classList.add('single');
        drawFacts(save, null);
    };

    /* ---- Typing the six words ---- */

    const drawCodeForm = (older = false, text = '') => {
        // `accepted` is the exact text that Python approved. An edit makes it stale at once.
        let ticket = 0, accepted = null, wasReady = null;
        const committed = new Set();
        const fields = Array.from({ length: older ? 1 : 6 }, (_, index) => {
            const field = el(older ? 'textarea' : 'input', 'px-field');
            Object.assign(field, { spellcheck: false, autocomplete: 'off', autocapitalize: 'none' });
            field.setAttribute('aria-label', older ? 'Older code' : `Word ${index + 1}`);
            field.dataset.nav = '';
            return field;
        });
        const value = () => fields.map(field => field.value.trim()).filter(Boolean).join(' ');
        const isReady = () => accepted !== null && accepted === value();

        // Good words are the only progress this page can see, so they alone move the trip on.
        const guide = () => sayStops(joinSteps(older), isReady() ? 1 : 0);
        const fault = message => say(message, joinSteps(older)[0], { icon: 'red-card' });
        const refresh = () => {
            const now = isReady();
            if (now === wasReady) return;
            wasReady = now;
            $('main').disabled = !now;
            drawLink('trip', {}, { name: 'First computer' }, { stops: JOIN, at: now ? 1 : 0 });
            guide();
        };

        const mark = (index, message) => fields.forEach((field, at) => {
            const wrong = at === index;
            field.setAttribute('aria-invalid', String(wrong));
            field.parentNode.classList.toggle('wrong', wrong);
            if (wrong) fault(message);
        });

        const check = () => {
            const mine = ++ticket, text = value(), full = older ? !!text : fields.every(field => field.value.trim());
            answered = false;
            refresh();
            bridge.checkCode(text, result => {
                if (mine !== ticket || step.step !== 'join' || !fields[0].isConnected) return;
                const filled = fields.map((_, at) => at).filter(at => fields[at].value.trim());
                const at = older ? 0 : filled[result.word - 1];
                // Leave a word alone while the player is still typing it.
                const typing = !older && document.activeElement === fields[at] && !committed.has(at);
                accepted = result.ok ? text : null;
                refresh();
                if (result.ok) { mark(-1); guide(); }
                else if (result.word && !typing && at !== undefined) mark(at, older ? result.message : result.message.replace(/\d+/, at + 1));  // Python skips empty fields
                else if (!result.word && full && (!older || committed.has(0))) { mark(older ? 0 : -1, result.message); fault(result.message); }
                else { mark(-1); guide(); }
            });
        };

        const fill = (tokens, from) => {
            tokens.forEach((token, at) => { if (fields[from + at]) { fields[from + at].value = token; committed.add(from + at); } });
            const next = fields.find(field => !field.value.trim());
            (next || fields[Math.min(from + tokens.length, 6) - 1]).focus();
            check();
        };
        // Six words fill the fields. A 12-word or 32-character code belongs in the other form.
        const paste = (raw, from) => {
            const words = raw.toLowerCase().match(/\p{L}+/gu) || [];
            if (/^[a-f0-9]{32}$/i.test(raw.trim().replace(/-/g, '')) || words.length > 6) {
                content.replaceChildren();
                drawCodeForm(true, raw.trim());
                content.querySelector('.px-field').focus();
                return true;
            }
            if (words.length < 2) return false;
            fill(words, words.length === 6 ? 0 : from);
            return true;
        };

        fields.forEach((field, index) => {
            field.addEventListener('input', () => {
                committed.delete(index);
                // A phone keyboard or a drop can put several words in one field.
                if (!older && /\S\s+\S/.test(field.value)) return void paste(field.value, index);
                check();
            });
            field.addEventListener('blur', () => { if (field.value.trim()) { committed.add(index); check(); } });
            field.addEventListener('paste', event => { if (!older && paste(event.clipboardData.getData('text'), index)) { event.preventDefault(); event.stopPropagation(); } });
            field.addEventListener('keydown', event => {
                if (event.key !== 'Enter' && (event.key !== ' ' || older)) return;
                event.preventDefault();
                if (event.isComposing || !field.value.trim()) return;
                committed.add(index);
                const next = fields[index + 1] || (isReady() ? $('main') : null);
                next ? next.focus() : check();
            });
        });

        $('title').textContent = older ? 'Enter the older code' : step.title;
        content.append(el('h2', 'px-heading', older ? 'Type or paste 12 words, or 32 letters and numbers' : 'Type or paste all six words'));
        if (older) {
            fields[0].value = text;
            content.append(el('label', 'older', fields[0]));
        } else content.append(el('ol', 'words', ...fields.map(field => el('li', '', field))));
        refresh();
        content.paste = older ? null : raw => paste(raw, 0);
        button('extra', older ? 'Six words' : 'Older code', () => {
            content.replaceChildren();
            drawCodeForm(!older);
            content.querySelector('.px-field').focus();
        });
        button('main', step.options[0], () => { if (isReady()) send('answerCode', value()); }, true);
        if (text) { committed.add(0); check(); }
    };

    /* ---- Answers ---- */

    // The last visible row fades while there are more below it.
    const fade = () => content.classList.toggle('more', content.scrollHeight - content.scrollTop - content.clientHeight > 4);
    content.addEventListener('scroll', fade, { passive: true });
    window.addEventListener('resize', fade);

    const button = (id, text, act, disabled = false) => {
        const node = $(id);
        node.textContent = text;
        node.hidden = false;
        node.disabled = disabled;
        node.onclick = act;
    };
    // A step takes one answer, however slowly the next step arrives.
    let page = 0, run = 0, shownAt = 0, answered = false;
    const send = (method, value) => {
        if (!bridge || answered || performance.now() - shownAt < 500) return;  // Too soon to have read it
        answered = true;
        bridge[method](value);
    };
    const answer = index => { if (index >= 0) send('answer', index); };

    // The buttons of two steps are in the same place. A double click, or a press that is
    // still held, belongs to the step it began on and must not reach the next one.
    for (const type of ['mousedown', 'click']) {
        document.addEventListener(type, event => {
            if (type === 'mousedown' && event.detail <= 1) run = page;
            if (!event.isTrusted || !event.detail || run === page) return;
            event.preventDefault();
            event.stopImmediatePropagation();
        }, true);
    }

    // Qt focuses the first button when it opens the window. Typing six words would then press
    // it at the first space, so focus only counts once the player has done something.
    let touched = false;
    for (const type of ['keydown', 'mousedown', 'paste']) document.addEventListener(type, () => { touched = true; }, true);
    document.addEventListener('focusin', event => {
        if (touched) return;
        event.stopImmediatePropagation();
        event.target.blur();
    }, true);

    window.showStep = next => {
        // The menu comes back after its switch changes. That is the same step for the player.
        const same = !!step && step.step === 'menu' && next.step === 'menu';
        const again = same ? rowsOf().indexOf(current()) : -1;
        answered = false;
        if (!same) {
            page += 1;
            touched = false;
            shownAt = performance.now();
            document.activeElement.blur();  // Enter must not go on to the new main button.
        }
        // Only a comparison, its confirmation and the restart continue the pairing trip.
        if (!['compare', 'confirm', 'ready'].includes(next.step) || (next.step === 'compare' && next.reason !== 'first')) trip = null;
        if (next.pairing) trip = JOIN;  // The window can be a new one after a sync.
        step = next;
        picked = -1;
        rest = null;
        delete document.body.dataset.pick;
        document.title = $('title').textContent = step.title;
        document.body.dataset.step = step.step;
        content.replaceChildren();
        link.removeAttribute('role');
        link.hidden = false;
        content.paste = null;
        for (const id of ['extra', 'main']) $(id).hidden = true;
        $('main').classList.remove('danger');
        button('cancel', { menu: 'Close', notice: 'Close', ready: 'Later' }[step.step] || 'Cancel', () => bridge && bridge.cancel());
        screens[step.step]();
        content.scrollTop = 0;
        fade();
        if (again >= 0) point(rowsOf()[again], true);
    };

    /* ---- One cursor for the mouse and the keyboard ---- */

    const rowsOf = () => [...document.querySelectorAll(PLACES)];
    const current = () => document.querySelector('.current');
    const target = place => place.matches('.save-pick') ? place : place.querySelector('[data-nav]');

    const point = (place, focus) => {
        const before = current();
        if (before !== place) {
            if (before) before.classList.remove('current');
            if (place) { place.classList.add('current'); if (place.explain) place.explain(); }
            else if (rest) rest();
        }
        if (focus && place) target(place).focus();
    };
    document.addEventListener('focusin', event => point(event.target.closest(PLACES)));
    document.addEventListener('pointermove', event => {
        const place = event.target.closest(PLACES);
        if (!place || place === current()) return;
        const active = document.activeElement;
        if (active && active !== document.body && !active.matches('.px-field')) active.blur();
        point(place);
    });

    // Without the downloaded sprites, the text takes the icon's place.
    $('help-icon').onerror = () => { $('help-icon').hidden = true; };
    $('help-icon').onload = () => { $('help-icon').hidden = false; };

    // Nearest control in the direction of the arrow key.
    const boxOf = node => (node.closest('.px-row') || node).getBoundingClientRect();
    const reach = (from, key) => {
        const a = boxOf(from), sideways = key === 'ArrowLeft' || key === 'ArrowRight', back = key === 'ArrowLeft' || key === 'ArrowUp';
        let best = null, least = Infinity;
        for (const node of document.querySelectorAll('[data-nav]')) {
            if (node === from || node.disabled || !node.offsetParent) continue;
            const b = boxOf(node);
            const [near, far, low, high, low2, high2] = sideways ? [a.left, a.right, a.top, a.bottom, b.top, b.bottom] : [a.top, a.bottom, a.left, a.right, b.left, b.right];
            const gap = back ? near - (sideways ? b.right : b.bottom) : (sideways ? b.left : b.top) - far;
            if (gap < -8) continue;
            const apart = Math.max(0, low2 - high, low - high2);
            if (sideways && apart > 0) continue;
            const score = gap + apart * 2 + Math.abs(low + high - low2 - high2) / 40;
            if (score < least) [best, least] = [node, score];
        }
        return best;
    };
    const first = () => {
        if (current()) return target(current());
        if (step.step === 'confirm' || step.step === 'ask' || step.step === 'ready') return $('cancel');  // The safe choice
        return document.querySelector('#content [data-nav], #link [data-nav]') || ['extra', 'main', 'cancel'].map($).find(node => !node.hidden && !node.disabled);
    };

    document.addEventListener('keydown', event => {
        if (!step || event.defaultPrevented || event.isComposing) return;
        const { key } = event, active = document.activeElement;
        if (key === 'Escape') { event.preventDefault(); return void bridge.cancel(); }
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        const lost = !active || active === document.body;
        // A held key must not run on into the next step.
        if (event.repeat && (key === 'Enter' || key === ' ')) return void event.preventDefault();
        if (/^Arrow/.test(key)) {
            if (active && active.matches('.px-field')) {
                const { selectionStart: start, selectionEnd: end, value } = active;
                if (key === 'ArrowLeft' && (start !== end || start > 0)) return;
                if (key === 'ArrowRight' && (start !== end || end < value.length)) return;
                if (active.matches('textarea') && value && (key === 'ArrowUp' ? start > 0 : key === 'ArrowDown' && end < value.length)) return;
            }
            event.preventDefault();
            if (lost) return void first().focus();
            const line = active.closest('.px-row');
            if (line && 'toggle' in line && (key === 'ArrowLeft' || key === 'ArrowRight')) { if (line.toggle !== (key === 'ArrowRight')) active.click(); return; }
            const next = reach(active, key);
            if (next) { next.focus(); (next.closest('.px-row') || next).scrollIntoView({ block: 'nearest' }); }
        } else if (lost && (key === 'Enter' || key === ' ')) {
            event.preventDefault();
            first().focus();
        } else if (lost && key.length === 1 && step.step === 'join') {
            // Typing starts in the first empty field, so the window can open without a cursor.
            const field = [...content.querySelectorAll('.px-field')].find(node => !node.value);
            if (field) field.focus();
        }
    });
    document.addEventListener('paste', event => {
        if (content.paste && content.paste(event.clipboardData.getData('text'))) event.preventDefault();
    });

    new QWebChannel(qt.webChannelTransport, channel => {
        bridge = channel.objects.sync;
        bridge.ready();
    });
})();
