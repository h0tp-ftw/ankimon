// The Pokémon PC: every Pokémon the player owns, in boxes, with the details and the
// moves of the chosen one. pc_data.py sorts, filters and saves. This page keeps the
// order, the filters, the open box and the chosen Pokémon, and asks for what it shows.
//
// Names come from saves, so everything is built from DOM nodes and never from HTML.

(function () {
    'use strict';

    const ITEMS = '../user_files/sprites/items/';
    const NO_SPRITE = '../user_files/sprites/front_default/0.png';
    const TIP_DELAY = 1000;  // Long enough not to open while the mouse is passing

    // What the boxes can be sorted by. `short` stands before the number on a tile.
    const HIGH = ['Highest first', 'Lowest first'];
    const SORTS = {
        cp: {name: 'CP', short: 'CP', order: HIGH},
        level: {name: 'Level', order: HIGH},
        date: {name: 'Date caught', order: ['Newest first', 'Oldest first']},
        name: {name: 'Name', order: ['Z to A', 'A to Z']},
        id: {name: 'Number', order: HIGH},
        friendship: {name: 'Friendship', order: HIGH},
        iv: {name: 'IV total', short: 'IVs', order: HIGH},
        ev: {name: 'EV total', short: 'EVs', order: HIGH},
        hp: {name: 'HP', short: 'HP', order: HIGH},
        atk: {name: 'Attack', short: 'Atk', order: HIGH},
        def: {name: 'Defense', short: 'Def', order: HIGH},
        spa: {name: 'Sp. Atk', short: 'SpA', order: HIGH},
        spd: {name: 'Sp. Def', short: 'SpD', order: HIGH},
        spe: {name: 'Speed', short: 'Spe', order: HIGH},
    };
    const TYPES = [
        'Normal', 'Fire', 'Water', 'Electric', 'Grass', 'Ice', 'Fighting', 'Poison', 'Ground',
        'Flying', 'Psychic', 'Bug', 'Rock', 'Ghost', 'Dragon', 'Dark', 'Steel', 'Fairy',
    ];
    const TIERS = ['Normal', 'Legendary', 'Mythical', 'Baby', 'Ultra', 'Paradox', 'Fossil', 'Starter', 'Mega', 'Gmax'];
    const NO_FILTERS = {search: '', type: '', gen: 0, tier: '', favorite: false, gift: false, shiny: false, holding: false};

    const MARKS = {
        ready: ['ready', 'Ready to evolve.'],
        day: ['day', 'Ready to evolve during the day.'],
        evening: ['evening', 'Ready to evolve in the evening.'],
        night: ['night', 'Ready to evolve at night.'],
    };
    const PERIODS = {day: 'Day', evening: 'Evening', night: 'Night'};

    // What the chart can show, up to `max`. More than `best` can't be reached.
    const CHARTS = [
        {name: 'Stats', key: 'value', max: 150},
        {name: 'IVs', key: 'iv', max: 31, best: 31, all: 186},
        {name: 'EVs', key: 'ev', max: 252, best: 252, all: 510},
    ];
    const CLOCKWISE = ['hp', 'atk', 'def', 'spe', 'spd', 'spa'];  // From the top, as in the games

    const COLUMNS = [
        ['n', 'Move'], ['tn', 'Type'], ['class', 'Class'],
        ['power', 'Power'], ['accuracy', 'Accuracy'], ['pp', 'PP'],
    ];

    const state = {
        query: {...NO_FILTERS, sort: 'cp', descending: true, box: 0, size: 45},
        page: null,       // The last answer to getBox
        clock: null,      // The newest time from Python
        details: null,    // The chosen Pokémon
        tab: 'moves',
        chart: 0,         // What the chart on the Stats tab shows, in CHARTS
        picked: null,     // The evolution that the player picked in the tree, by species
        moves: null,      // While the move picker is open: {mon, slot, old, level, tms, source, sort, up}
        items: null,      // While the item picker is open: {mon, list}
        busy: false,      // An action is waiting for Python
        follow: null,     // The last one that was clicked in the box, until the box is sure to have it
        closed: null,     // The one whose details just closed, so that the box still has it
        slot: 0,          // Where the last chosen Pokémon is in its box
        fromTeam: false,  // It was chosen in the team, so the keyboard goes back there
        outdated: false,  // The details have to be read again after the open pop-up
    };
    let bridge = null;

    // ---------------- Helpers ----------------
    const $ = (id) => document.getElementById(id);
    const number = (value) => Number(value || 0).toLocaleString('en-US');
    // Older Qt versions have neither Array.at nor checkVisibility.
    const last = (list) => list[list.length - 1];
    const isVisible = (part) => part.getClientRects().length > 0 && getComputedStyle(part).visibility !== 'hidden';
    const isNarrow = () => matchMedia('(max-width: 760px)').matches;

    function el(tag, props = {}, ...children) {
        const node = document.createElement(tag);
        for (const [key, value] of Object.entries(props)) {
            if (value === undefined || value === false) continue;
            if (key in node && typeof value !== 'string') node[key] = value;
            else if (key === 'text') node.textContent = value;
            else node.setAttribute(key, value === true ? '' : value);
        }
        node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
        return node;
    }

    function icon(name) {
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
        use.setAttribute('href', `#icon-${name}`);
        svg.setAttribute('aria-hidden', 'true');
        svg.append(use);
        return svg;
    }

    // In foil if it is shiny or a gift
    function nameNodes(name, shiny, gift) {
        const words = [shiny && 'Shiny', gift && 'Gift'].filter(Boolean);
        if (!words.length) return [name];
        return [el('span', {class: words.map((word) => `px-${word.toLowerCase()}`).join(' ')}, el('span', {class: 'sr-only', text: `${words.join(' ')} `}), name)];
    }

    // A sentence from Python in which `mon` has its name in foil, and at the end the new one
    // if it was renamed. A name can be a part of another word, which stays as it is.
    function sentence(text, mon, newName) {
        if (!mon?.shiny && !mon?.gift) return [text];
        const nodes = [];
        const letter = /[\p{L}\p{N}]/u;
        let at = -1;
        do at = text.indexOf(mon.name, at + 1);
        while (at >= 0 && (letter.test(text[at - 1] || '') || letter.test(text[at + mon.name.length] || '')));
        if (at >= 0) {
            nodes.push(text.slice(0, at), ...nameNodes(mon.name, mon.shiny, mon.gift));
            text = text.slice(at + mon.name.length);
        }
        if (!newName || newName === mon.name || !text.endsWith(` ${newName}.`)) return [...nodes, text];
        return [...nodes, text.slice(0, -newName.length - 1), ...nameNodes(newName, mon.shiny, mon.gift), '.'];
    }

    const typeColor = (type) => `var(--type-${(TYPES.includes(type) ? type : 'Normal').toLowerCase()})`;
    const typeLabel = (type, label) => el('span', {
        class: 'px-type', style: `--type: ${typeColor(type)}`, text: label || type,
    });

    // A picture that is missing leaves its place empty. Setting the same address again
    // would start its animation over.
    function setSprite(image, url) {
        const address = url || NO_SPRITE;
        if (image.getAttribute('src') === address) return;
        image.onerror = () => { image.onerror = null; image.src = NO_SPRITE; };
        image.src = address;
    }

    // Pictures that are loaded can be shown without a flash of the last ones.
    function loaded(urls) {
        const pictures = urls.filter(Boolean).map((url) => {
            const image = new Image();
            image.src = url;
            return image.decode().catch(() => {});
        });
        return Promise.race([Promise.all(pictures), new Promise((done) => setTimeout(done, 250))]);
    }

    function call(method, ...args) {
        return new Promise((done) => {
            if (bridge?.[method]) bridge[method](...args, (answer) => done(answer || {ok: false}));
            else done({ok: false});
        });
    }

    let toastTimer = null;
    function toast(message, isError) {
        $('toast').replaceChildren(...[message].flat());
        $('toast').classList.toggle('error', Boolean(isError));
        $('toast').classList.add('visible');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => $('toast').classList.remove('visible'), 3200);
    }

    // ---------------- Boxes ----------------
    let asked = 0;    // Only the newest answer counts.
    let painted = 0;  // The request that is on the page

    // As many Pokémon as the window has room for. The stylesheet knows how many that are.
    function roomInBox() {
        const style = getComputedStyle(document.body);  // The box itself can still have the last ones.
        const columns = state.details && !isNarrow() ? '--beside' : '--columns';
        return style.getPropertyValue(columns) * style.getPropertyValue('--rows');
    }

    // The columns change together with the Pokémon in them, or these would jump twice.
    function fitBox() {
        if (state.page && roomInBox() !== state.query.size) loadBox();
        else $('box').classList.toggle('beside', Boolean(state.details));
    }

    // With `show`, the box that has this Pokémon. A resize or a catch can overtake that
    // request, so it goes on with the next one until the box is there.
    let showing = null;
    // The number of the Pokémon in the middle of the box that the player opened last. A box
    // of another size has the same one in it, so most of the others stay in view too. The
    // first box stays the first.
    let middle = 0;
    let middleBefore = null;  // The same when the details opened. The player comes back to it.
    const middleOf = (box, size, held = size) => box && box * size + Math.floor(held / 2);
    async function loadBox(changes = {}, show = null) {
        const {query} = state;
        const asks = Object.keys(changes).length > 0;
        const room = roomInBox();
        const resized = room !== query.size;
        const chosen = tileFor(wanted || state.closed);  // Its details can still be on the way.
        state.closed = null;
        showing = asks ? null : show || showing || (resized && chosen ? chosen.dataset.id : null);
        if (resized) Object.assign(query, {size: room, box: Math.floor(middle / room)});
        Object.assign(query, changes);
        if (asks) middle = middleOf(query.box, query.size);
        if (asks || show) middleBefore = null;
        if (asks) state.follow = null;
        paintFilters();
        const request = ++asked;
        const page = await call('getBox', JSON.stringify({...state.query, show: showing}));
        if (request !== asked) return;
        if (!page.ok) {
            toast(page.message || 'Your Pokémon could not be loaded.', true);
            return;
        }
        // The player has clicked another one while this was on its way.
        const {follow} = state;
        state.follow = null;
        if (follow && follow === wanted && !page.pokemon.some((mon) => mon.id === follow)) {
            showing = follow;
            loadBox();
            return;
        }
        state.follow = follow;
        await loaded([...page.pokemon, ...page.team || []].map((mon) => mon.sprite));
        if (request !== asked) return;
        if (state.follow !== follow) {
            loadBox();
            return;
        }
        painted = request;
        state.follow = null;
        state.page = page;
        state.query.box = page.box;
        paintBox();
        // It can also have moved on to the chosen one, away from where the middle was.
        if (asks || show || Math.floor(middle / page.size) !== page.box) middle = middleOf(page.box, page.size, page.pokemon.length);
        showing = null;
    }

    // Another order or filter starts at the first box again.
    const filter = (changes) => loadBox({box: 0, ...changes});
    const isFiltered = () => Object.entries(NO_FILTERS).some(([key, value]) => state.query[key] !== value);

    async function clearFilters(event) {
        const button = event.currentTarget;
        const hadFocus = document.activeElement === button;
        $('search').value = '';
        await filter({...NO_FILTERS});
        // The button is gone now.
        if (hadFocus) focusOn(button.id ? $('sort') : tiles()[0]) || focusOn($('sort')) || focusOn($('open-filters'));
    }

    function flip(offset) {
        if (drag?.ghost) return;  // The mouse holds one of this box.
        const {box, boxes} = state.page || {boxes: 0};
        if (boxes > 1) loadBox({box: (box + offset + boxes) % boxes});
    }

    function paintFilters() {
        const {query} = state;
        const [first, last] = SORTS[query.sort].order;
        $('sort').value = query.sort;
        $('order').querySelector('.choice').textContent = query.descending ? first : last;
        $('order').setAttribute('aria-label', `Order: ${query.descending ? first : last}`);
        $('type').value = query.type;
        $('gen').value = String(query.gen);
        $('tier').value = query.tier;
        for (const button of document.querySelectorAll('[data-filter]')) {
            button.setAttribute('aria-pressed', String(query[button.dataset.filter]));
        }
        $('clear-search').classList.toggle('hidden', !query.search);
        $('clear-filters').disabled = !isFiltered();
        // The funnel is blue while it holds something back. The search shows that itself.
        const count = Object.entries(NO_FILTERS).filter(([key, value]) => key !== 'search' && query[key] !== value).length;
        const funnel = $('open-filters');
        funnel.classList.toggle('lit', count > 0);
        funnel.dataset.tip = count ? `${count} ${count === 1 ? 'filter is' : 'filters are'} on.` : 'Sort and filter';
        funnel.setAttribute('aria-label', count ? `Sort and filter, ${count} on` : 'Sort and filter');
    }

    // Sprites come from Python as still pictures then, and pc.css and sky.js stop the rest.
    function paintStill(still) {
        document.body.classList.toggle('still', still);
        $('still').setAttribute('aria-pressed', String(still));
    }

    async function toggleStill() {
        const still = !document.body.classList.contains('still');
        paintStill(still);
        const saving = call('disableAnimations', still);
        // Calls keep their order, so these already get the other pictures. The box also
        // says what is saved, in case this was not.
        loadBox();
        if (wanted) select(wanted, true);
        const {ok, message} = await saving;
        if (!ok && message) toast(message, true);
    }

    function mark(kind, className) {
        const [name, tip] = MARKS[kind];
        return el('span', {class: className, role: 'img', 'aria-label': tip, 'data-tip': tip}, icon(name));
    }

    function buildTile(slot) {
        const image = el('img', {alt: '', decoding: 'sync'});
        return el('button', {class: 'mon px-tile', 'data-slot': String(slot), tabindex: '-1'},
            el('span', {class: 'picture'}, image), el('span', {class: 'marks'}),
            el('span', {class: 'name'}), el('span', {class: 'numbers'}), el('span', {class: 'card'}));
    }

    function paintTile(tile, mon) {
        const [picture, marks, name, numbers] = tile.children;
        tile.classList.toggle('vacant', !mon);
        tile.classList.toggle('favorite', Boolean(mon?.fav));
        tile.classList.toggle('friend', Boolean(mon?.bff));
        tile.classList.toggle('gift', Boolean(mon?.g));
        tile.disabled = !mon;
        tile.dataset.id = mon?.id || '';
        picture.querySelector('.px-chains')?.remove();
        if (!mon) return;
        setSprite(picture.firstElementChild, mon.sprite);
        if (mon.unusable) {
            const chains = el('canvas', {class: 'px-chains', width: '96', height: '96', 'aria-hidden': 'true'});
            picture.append(chains);
            pixelChains.hold(chains, picture.firstElementChild);
        }
        marks.replaceChildren(...[
            mon.bff && el('span', {class: 'sr-only', text: 'Best friend'}),
            mon.fav && el('span', {class: 'sr-only', text: 'Favorite'}),
            markOf(mon),
        ].filter(Boolean));
        name.replaceChildren(...nameNodes(mon.n, mon.s, mon.g));
        // The number that the boxes are sorted by. A name or a date leaves room for the level.
        const {short = ''} = SORTS[state.query.sort];
        const level = el('span', {class: 'level'}, 'Lv ', el('b', {text: String(mon.l)}));
        numbers.replaceChildren(level, ...(mon.v != null ? [el('span', {}, short && `${short} `, el('b', {text: mon.v}))] : []));
    }

    // A lock, or an evolution that is ready or waits for a time of day
    const markOf = (mon) => (mon.unusable ? el('span', {class: 'wait locked', role: 'img', 'aria-label': mon.unusable}, icon('lock'))
        : mon.evo && mark(mon.evo, mon.evo === 'ready' ? 'ready' : 'wait'));

    // Each sentence on its own line
    const inLines = (text) => text.replaceAll('. ', '.\n');

    // A gift that waits for a trainer level shakes its chains, but it can't get out.
    function rattle(place) {
        const chains = place?.querySelector('.px-chains:not(.hidden)');
        if (chains && !document.body.classList.contains('still')) pixelChains.rattle(chains, place.querySelector('img'));
    }

    const giftFrom = (gift) => (gift.from ? `A gift from ${gift.from}.` : 'A gift.');

    // What its place in the box or the team has no room for
    const tipOf = (mon, name) => [
        name.scrollWidth > name.clientWidth && mon?.n,
        mon?.unusable && inLines(mon.unusable),
        ...(mon?.g ? [giftFrom(mon.g), mon.g.note && `“${mon.g.note}”`] : []),
        mon?.bff && 'Your best friend: nobody has more friendship.',
    ].filter(Boolean).join('\n');

    // Center what the eye sees. Sprites have an empty edge, and `art` says where the
    // Pokémon is in its picture. One that is too large for its tile is made smaller.
    function fitTiles() {
        const columns = getComputedStyle($('box')).getPropertyValue('--columns');
        for (const tile of tiles()) {
            // The light on the cards passes over the box from its upper left corner.
            const {slot} = tile.dataset;
            tile.style.setProperty('--wave', (slot % columns) + Math.floor(slot / columns));
            const [name, picture] = [tile.querySelector('.name'), tile.querySelector('.picture')];
            const mon = state.page.pokemon[slot];
            tile.dataset.tip = tipOf(mon, name);
            fitPicture(picture, mon?.art, 8);
        }
    }

    function fitPicture(picture, art, edge) {
        const {clientWidth: width, clientHeight: height} = picture;
        if (!height) return;  // Sprites are hidden.
        const [x, y, w, h, fullWidth, fullHeight] = art || [0, 0, 96, 96, 96, 96];
        const scale = Math.min(1, (width - edge) / w, height / h);
        const {style} = picture.firstElementChild;
        style.width = `${fullWidth * scale}px`;
        style.height = `${fullHeight * scale}px`;
        style.left = `${Math.round(width / 2 - (x + w / 2) * scale)}px`;
        style.top = `${Math.round(height / 2 - (y + h / 2) * scale)}px`;
        // A sprite that is shrunk loses whole lines of pixels unless it is smoothed.
        style.imageRendering = scale < 1 ? 'auto' : '';
    }

    // ---------------- Team ----------------
    const slots = () => [...document.querySelectorAll('.slot:not(:disabled)')];
    const slotFor = (id) => slots().find((slot) => slot.dataset.id === String(id));

    function buildSlot(place) {
        return el('button', {class: 'slot px-tile', 'data-place': String(place), tabindex: '-1'},
            el('span', {class: 'picture'}, el('img', {alt: '', decoding: 'sync'})),
            el('span', {class: 'words'}, el('span', {class: 'name'}), el('span', {class: 'numbers'})),
            el('span', {class: 'marks'}));
    }

    // Six places, or a line that says why there are none. `team` is null if it can't be read.
    function paintTeam(team) {
        const active = document.activeElement;
        $('slots').classList.toggle('hidden', !team);
        $('team-note').classList.toggle('hidden', Boolean(team));
        if (!team) {
            if (active?.matches('.slot')) focusOn(tiles()[0]);
            return;
        }
        const list = $('slots');
        while (list.childElementCount < 6) list.append(buildSlot(list.childElementCount));
        for (const slot of list.children) {
            const mon = team[slot.dataset.place];
            const [picture, words, marks] = slot.children;
            const [name, numbers] = words.children;
            slot.disabled = !mon;
            slot.dataset.id = mon?.id || '';
            slot.classList.toggle('damaged', Boolean(mon?.damaged));
            setSprite(picture.firstElementChild, mon?.sprite);
            name.replaceChildren(...(mon ? nameNodes(mon.n, mon.s, mon.g) : ['Empty']));
            numbers.replaceChildren(...(mon && !mon.damaged ? [el('span', {}, 'Lv ', el('b', {text: String(mon.l)}))] : []),
                ...(mon?.main ? [el('span', {class: 'main', text: 'In battle'})] : []));
            marks.replaceChildren(...[mon && markOf(mon)].filter(Boolean));
        }
        fitSlots();
        enterTeamAt(slots().find((slot) => slot.tabIndex === 0) || slots()[0]);
        // The last member moved up or is gone, and the keyboard was on its place.
        if (active?.matches('.slot') && active.disabled) focusOn(last(slots()) || tiles()[0]);
    }

    // Tab goes to one slot, as in the box, and the arrow keys to the others.
    function enterTeamAt(entry) {
        for (const slot of $('slots').children) slot.tabIndex = slot === entry ? 0 : -1;
    }

    function fitSlots() {
        for (const slot of $('slots').children) {
            const mon = state.page?.team?.[slot.dataset.place];
            const name = slot.querySelector('.name');
            slot.dataset.tip = mon?.damaged ? 'Its data is damaged. Click it to remove it from the team.'
                : mon ? tipOf(mon, name)
                    : 'Drag a Pokémon here, or right-click it in the box.';
            fitPicture(slot.firstElementChild, mon?.art, 4);
        }
    }

    function paintBox() {
        const {page} = state;
        paintStill(page.still);
        const grid = $('box');
        grid.classList.toggle('beside', Boolean(state.details));
        // The cursor goes with its Pokémon to the new place, unless that is in another box.
        const active = document.activeElement;
        const focused = grid.contains(active) && active.dataset.id;
        while (grid.childElementCount > page.size) grid.lastElementChild.remove();
        while (grid.childElementCount < page.size) grid.append(buildTile(grid.childElementCount));
        const tiles = [...grid.children];
        paintTeam(page.team);
        tiles.forEach((tile, slot) => paintTile(tile, page.pokemon[slot]));
        if (!page.team) endDrag();  // It can't be read any more.
        markDragged();
        // The tile of the open commands can have another Pokémon now.
        if (commands && (commands.tile.dataset.id !== commands.id || !commands.tile.isConnected)) closeMenu();
        markChosen();
        if (focused) (tileFor(focused) || (active.isConnected && !active.disabled ? null : last(tiles.filter((tile) => tile.dataset.id))))?.focus({preventScroll: true});

        $('box-number').textContent = page.box + 1;
        $('box-count').textContent = page.boxes > 1 ? `of ${number(page.boxes)}` : '';
        // Room for the longest title, so that the arrow stays under the mouse
        // and the funnel where it is with every filter
        const most = Math.ceil(page.stored / page.size);
        $('box-title').querySelector('.page-title').dataset.longest = most > 1 ? `Box ${most} of ${number(most)}` : '';
        for (const arrow of [$('previous-box'), $('next-box')]) {
            arrow.classList.toggle('hidden', most < 2);
            arrow.classList.toggle('absent', page.boxes < 2);
        }
        // With a filter, a low window has no room for the word.
        $('count').replaceChildren(`${isFiltered() ? `${number(page.shown)} of ` : ''}${number(page.total)}`,
            el('span', {class: isFiltered() && 'word', text: ' Pokémon'}));
        paintClock(page.clock);

        grid.classList.toggle('hidden', !page.shown);
        $('empty').classList.toggle('hidden', page.shown > 0);  // It takes half of the room.
        fitTiles();
        // One clock for all, also for a Pokémon that has just become a favorite.
        for (const light of grid.getAnimations({subtree: true})) {
            if (light.animationName === 'card-light') light.startTime = 0;
        }
        paintEmpty(page);
        // The focus was on a slot that is empty now.
        if (document.activeElement === document.body && grid.dataset.focus) focusOn(tileFor(state.details?.id) || tiles[0]);
        delete grid.dataset.focus;
    }

    // Why there is nothing in the box. Who looks for gifts and has none learns where they are.
    function paintEmpty({shown, total, gifts, on_team: onTeam}) {
        const wantsGift = !shown && state.query.gift && !gifts;
        const [picture, words, clear] = $('empty').children;
        $('empty').classList.toggle('no-gifts', wantsGift);
        picture.onerror = () => { picture.hidden = true; };
        if (wantsGift) picture.src = '../user_files/sprites/front_default/113.png';  // Chansey
        words.textContent = wantsGift ? 'No gifts yet, we give them away on Discord for bug reports and events.'
            : !total ? 'Your PC is empty. Catch a Pokémon while you review.'
                : !isFiltered() ? 'All your Pokémon are on your team.'
                    : onTeam ? `No Pokémon in the boxes match, but ${onTeam} on your team ${onTeam === 1 ? 'does' : 'do'}.` : 'No Pokémon match.';
        clear.classList.toggle('hidden', !isFiltered() && !wantsGift);
    }

    async function joinDiscord() {
        const {ok, message} = await call('openDiscord');
        if (!ok && message) toast(message, true);
    }

    function paintClock(clock = state.clock) {
        state.clock = clock;
        // The team comes first where there is little room, and so do the filters.
        const isLow = innerHeight < (isNarrow() ? 750 : 719);
        $('sky').classList.toggle('low', isLow);
        $('sky').classList.toggle('timeless', innerHeight < (isNarrow() ? 640 : 590));
        if (!clock?.time) return;
        $('clock').firstElementChild.textContent = `${PERIODS[clock.period]}, `;
        $('clock').lastElementChild.textContent = [clock.time, clock.zone].filter(Boolean).join(' ');
        const {clientWidth: width} = $('sky');
        if (width) window.pixelSky($('sky').firstElementChild, clock, isLow ? Math.min(width, 140) : width);
    }

    const tiles = () => [...document.querySelectorAll('.mon:not(.vacant)')];
    const tileFor = (id) => tiles().find((tile) => tile.dataset.id === String(id));

    // Tab goes to one tile of the box, and the arrow keys to the others.
    function markChosen() {
        const chosen = tileFor(state.details?.id);
        if (chosen) state.slot = Number(chosen.dataset.slot);
        for (const tile of $('box').children) tile.setAttribute('aria-current', String(tile === chosen));
        for (const slot of $('slots').children) slot.setAttribute('aria-current', String(!slot.disabled && slot.dataset.id === state.details?.id));
        const entry = chosen || tiles()[0];
        if (!tiles().some((tile) => tile.tabIndex === 0) || chosen) {
            for (const tile of $('box').children) tile.tabIndex = tile === entry ? 0 : -1;
        }
    }

    // ---------------- The chosen Pokémon ----------------
    let wanted = null;

    // `next` is the one that the box should have after the details have closed.
    async function select(id, quietly = false, next = state.details?.id) {
        wanted = id;
        if (id === null) {
            closePopUps();
            state.closed = next;
            state.details = null;
            showPanel(false);
            return;
        }
        const details = await call('getDetails', id);
        if (wanted !== id) return;
        if (!details.ok) {
            // It isn't news for the player that another save has other Pokémon.
            if (!quietly) toast(details.message || 'That Pokémon is no longer in your PC.', true);
            select(null);
            loadBox();
            return;
        }
        await loaded([details.sprite]);
        if (wanted === id) setDetails(details);
    }

    // Not all have an evolution, or a note from who gave them.
    function hasTab(mon, tab) {
        if (tab === 'evolution') return Boolean(mon.evolution);
        return tab !== 'note' || Boolean(mon.gift?.note);
    }

    // A click or an arrow key on a tile of the box or the team
    function choose(tile) {
        if (tile.matches('.damaged')) return;
        state.fromTeam = tile.matches('.slot');
        state.follow = state.fromTeam ? null : tile.dataset.id;
        select(tile.dataset.id);
    }

    function setDetails(details) {
        const other = details.id !== state.details?.id;
        // A pop-up is about the last one. Without one, it came from a right click.
        if (other && state.details) closePopUps();
        if (other) state.picked = null;
        state.details = details;
        if (!hasTab(details, state.tab)) state.tab = 'moves';
        paintPanel();
        if (other) $('panel-body').scrollTop = 0;
        showPanel(true);
        if (asked === painted) state.follow = null;
    }

    // Beside the details, a small window has no room for the long hint.
    function fitSearch() {
        const isShort = Boolean(state.details) && innerWidth <= 880;
        $('search').placeholder = isShort ? 'Search' : 'Name or number';
    }

    function showPanel(open) {
        const changed = $('panel').classList.contains('blank') === open;
        $('panel').classList.toggle('blank', !open);
        document.body.classList.toggle('panel-open', open);
        fitSearch();
        markChosen();
        fitPortrait();
        if (changed) {
            fitChart();
            fitEntry();
            fitEvolutions();
        }
        coverBox();
        if (!changed) return;
        if (open) middleBefore = middle;
        else if (middleBefore !== null) {
            middle = middleBefore;
            middleBefore = null;
        }
        fitBox();
    }

    // In a narrow window the details cover the box, so the keyboard has to leave it.
    function coverBox() {
        const covered = Boolean(state.details) && isNarrow();
        const parts = [document.querySelector('.main-content'), $('team')];
        const inBox = parts.some((part) => part.contains(document.activeElement));
        for (const part of parts) part.inert = covered;
        if (covered && inBox) $('close-panel').focus({preventScroll: true});
    }

    function closePanel() {
        const id = state.details?.id;
        const tile = state.fromTeam ? slotFor(id) || tileFor(id) : tileFor(id) || slotFor(id);
        select(null);
        focusOn(tile || tiles()[0]);
    }

    function paintPanel() {
        const mon = state.details;
        const inside = $('panel').contains(document.activeElement);
        const focused = document.activeElement?.closest?.('#panel [data-key]')?.dataset.key;
        const gender = {M: 'Male', F: 'Female'}[mon.gender];
        $('pc-number').replaceChildren(...[
            mon.nickname && el('span', {text: mon.species}),
            el('span', {text: `No. ${mon.number}`}),
        ].filter(Boolean));
        $('pc-name').replaceChildren(...nameNodes(mon.name, mon.shiny, mon.gift), ...(gender ? [el('span', {class: 'gender', role: 'img', 'aria-label': gender}, icon(gender.toLowerCase()))] : []));
        if (mon.gift) $('pc-name').firstElementChild.dataset.tip = giftFrom(mon.gift);
        $('pc-types').replaceChildren(...mon.types.map(({t, n}) => typeLabel(t, n)));
        $('favorite').setAttribute('aria-pressed', String(mon.favorite));
        $('favorite').dataset.tip = mon.favorite ? 'One of your favorites.' : 'Add it to your favorites.';
        $('favorite').querySelector('use').setAttribute('href', mon.favorite ? '#icon-favorite' : '#icon-favorite-off');

        $('pc-level').textContent = mon.level;
        $('pc-cp').textContent = number(mon.cp);
        $('pc-cp-part').dataset.tip = `Its battle strength, from its stats and level. At level 100 it would be ${number(mon.cp100)}.`;
        $('pc-picture').style.setProperty('--ground', typeColor(mon.types[0]?.t));
        setSprite($('pc-sprite'), mon.sprite);
        paintLock(mon);
        const {now, need} = mon.xp;  // Nothing is needed at the highest level.
        $('pc-xp').firstElementChild.style.setProperty('--level', `${need ? Math.min(100, (now / need) * 100) : 100}%`);
        $('pc-xp').lastElementChild.textContent = need ? `${number(Math.max(0, need - now))} XP to Lv ${mon.level + 1}` : 'Highest level';

        const {evolution} = mon;
        for (const tab of document.querySelectorAll('[data-tab]')) {
            tab.setAttribute('aria-current', String(tab.dataset.tab === state.tab));
            tab.classList.toggle('hidden', !hasTab(mon, tab.dataset.tab));
        }
        $('panel-tabs').querySelector('.px-alert').hidden = !evolution?.ready_id;
        $('panel-body').replaceChildren(...{moves: movesTab, stats: statsTab, evolution: evolutionTab, about: aboutTab, note: noteTab}[state.tab](mon));
        $('make-active').textContent = mon.main ? 'In battle' : 'Make active';
        $('make-active').disabled = mon.main;
        // A click says why it is off. The keyboard can still reach it.
        const unusable = mon.main ? '' : mon.unusable;
        $('make-active').setAttribute('aria-disabled', Boolean(unusable));
        $('make-active').setAttribute('aria-description', unusable);
        paintEvolve();  // It takes some of the room that the tab has.
        fitChart();
        fitEntry();
        fitEvolutions();
        const {held} = mon;
        $('held-item').replaceChildren(el('span', {text: held ? held.n : 'Give an item'}));
        $('held-item').setAttribute('aria-label', held ? `Held item: ${held.n}` : 'Give an item');
        $('held-item').dataset.tip = held ? `It holds ${held.n}.` : '';
        if (held) {
            const image = el('img', {alt: ''});
            setSprite(image, held.sprite);
            $('held-item').prepend(image);
        }
        for (const button of [$('trade'), $('release')]) {
            button.disabled = mon.main;
            button.dataset.tip = mon.main ? 'It is in battle. Make another Pokémon active first.' : '';
        }
        // The keyboard can still reach this one, and its tip.
        $('trade').setAttribute('aria-disabled', Boolean(mon.kept));
        if (mon.kept) {
            $('trade').disabled = false;
            $('trade').dataset.tip = mon.kept;
        }
        if (focused) $('panel').querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus({preventScroll: true});
        // The button that had the focus can be gone or off now. The open tab takes over.
        const active = document.activeElement;
        if (inside && (!$('panel').contains(active) || active.disabled || !isVisible(active))) $('panel-tabs').querySelector('[aria-current="true"]').focus({preventScroll: true});
        tipFor(null);
    }

    // A gift that waits for a trainer level is in chains. It earns no XP, so in place of that a
    // bar goes from Lv 1 to the level that the player needs, and shows where they are.
    const waits = (mon) => !mon.main && Boolean(mon.unusable);

    function paintLock(mon) {
        const chains = $('pc-picture').querySelector('.px-chains');
        chains.classList.toggle('hidden', !waits(mon));
        $('pc-lock').classList.toggle('hidden', !waits(mon));
        $('pc-xp').classList.toggle('hidden', waits(mon));
        pixelChains.hold(chains, $('pc-sprite'));  // Also when the last one was still shaking
        if (!waits(mon)) return;
        const {now, need} = mon.trainer;
        $('pc-lock').style.setProperty('--level', `${Math.max(0, (now - 1) / (need - 1)) * 100}%`);
        $('lock-need').textContent = need;
        $('lock-now').textContent = `You are at ${now}`;
        $('lock-now').style.setProperty('--digits', String(now).length);  // For its width
    }

    // Whole sizes keep the pixels square: twice as large, or as it is. The Pokémon
    // stands on the ground, wherever it is in its picture.
    function fitPortrait() {
        const image = $('pc-sprite');
        const {naturalWidth: width, naturalHeight: height} = image;
        const room = $('pc-picture').clientHeight;
        if (!width || !room || !state.details) return;
        const [x, y, w, h] = state.details.art || [0, 0, width, height];
        // Where chains are not twice as large, one in them isn't, either.
        const isLarge = 2 * h <= room && !(waits(state.details) && room < 192);
        const scale = isLarge ? 2 : Math.min(1, room / h);
        // One in chains hangs in the middle of them. A tall one stands lower.
        const feet = Math.max(0, waits(state.details) ? (room - h * scale) / 2 : Math.min(16, room - h * scale));
        image.style.width = `${width * scale}px`;
        image.style.marginLeft = `${(width / 2 - x - w / 2) * scale}px`;
        image.style.marginBottom = `${feet - (height - y - h) * scale}px`;
        image.style.imageRendering = scale < 1 ? 'auto' : '';
    }

    // ---------------- Tabs ----------------
    function movesTab(mon) {
        const rows = mon.moves.map((move, slot) => el('div', {class: 'move px-row', 'data-act': 'move', 'data-slot': String(slot)},
            el('button', {class: 'px-name', 'data-key': `move-${slot}`, text: move.n}),
            typeLabel(move.t, move.tn),
            mon.locks && el('button', {
                class: 'lock px-notch', 'data-act': 'lock', 'data-slot': String(slot), 'data-key': `lock-${slot}`,
                'aria-pressed': String(move.locked), 'aria-label': `Lock ${move.n}`,
                'data-tip': move.locked ? 'Locked. Auto move replacement keeps this move.' : 'Auto move replacement can replace this move. Lock it to keep it.',
            }, icon(move.locked ? 'lock' : 'unlock'))));
        if (mon.moves.length < 4) {
            rows.push(el('div', {class: 'move free px-row', 'data-act': 'move', 'data-slot': '-1'},
                el('button', {class: 'px-name', 'data-key': 'move-new', text: 'Learn a move'})));
        }
        return [...rows, ...changeLine(mon)];
    }

    // What Auto move replacement did last, until the moves change again.
    function changeLine({last_change: change}) {
        if (!change) return [];
        const names = (list) => list.flatMap((name, i) => [i ? (i === list.length - 1 ? ' and ' : ', ') : null, el('b', {text: name})]).filter(Boolean);
        const words = change.forgotten.length
            ? [...names(change.learned), ' replaced ', ...names(change.forgotten)]
            : ['It learned ', ...names(change.learned), ' by itself'];
        return [el('div', {class: 'change'}, el('p', {}, ...words),
            el('button', {class: 'px-button', 'data-act': 'take-back', 'data-key': 'take-back', text: 'Take back'}))];
    }

    function statsTab() {
        return [
            el('button', {id: 'chart-choice', class: 'px-stepper', 'data-act': 'chart', 'data-key': 'chart'},
                el('span', {class: 'px-arrow solid previous'}), el('span', {class: 'choice'}), el('span', {class: 'px-arrow solid next'})),
            el('div', {id: 'stat-chart', class: 'px-chart'}),
        ];
    }

    // As large as the panel allows
    function fitChart() {
        const place = $('stat-chart');
        const body = $('panel-body');
        if (!place?.clientWidth || !state.details) return;
        const {name, key, max, best, all} = CHARTS[state.chart];
        const {nature, stats} = state.details;
        $('chart-choice').querySelector('.choice').textContent = name;
        const shown = CLOCKWISE.map((id) => {
            const stat = stats.find(({k}) => k === id);
            const value = stat[key];
            if (best) return {name: stat.n, value, mark: value >= best ? 'best' : undefined};
            const [mark, words] = {1: ['up', 'Raised'], '-1': ['down', 'Lowered']}[stat.nature] || [];
            return {name: stat.n, value, mark, tip: mark && `${words} by its ${nature.n} nature.`};
        });
        const above = place.getBoundingClientRect().top - body.getBoundingClientRect().top + body.scrollTop;
        const width = place.clientWidth;
        window.pixelChart(place, {
            width,
            height: Math.floor(Math.max(150, Math.min(width * 0.92, body.clientHeight - above))),
            // A value that is higher makes the whole chart fit it.
            max: Math.max(max, ...shown.map(({value}) => value)),
            label: shown.map(({name: stat, value, tip}) => `${stat} ${value}${tip ? `, ${tip.toLowerCase().split(' ')[0]}` : ''}`).join(', '),
            stats: shown,
            total: all && `${number(shown.reduce((sum, {value}) => sum + value, 0))}/${all}`,
        });
    }

    // The entry gets smaller letters if they are all that it takes to show its end.
    function fitEntry() {
        const entry = $('panel-body').querySelector('.entry');
        if (!entry) return;
        entry.classList.remove('long');
        entry.classList.toggle('long', $('panel-body').scrollHeight > $('panel-body').clientHeight);
    }

    function turnChart(by) {
        state.chart = (state.chart + by + CHARTS.length) % CHARTS.length;
        fitChart();
    }

    // Once it is full, the tick in the tree says so.
    function friendshipBar({friendship: {now, goal}}) {
        if (!goal || now >= goal) return null;
        return el('div', {class: 'friendship'},
            el('p', {}, 'Friendship', el('b', {text: `${number(now)}/${number(goal)}`})),
            el('i', {class: 'px-meter', style: `--level: ${(now / goal) * 100}%`}));
    }

    const evolutions = window.evolutionTree({el, setSprite, typeColor, nameNodes});
    const fitEvolutions = () => evolutions.fit($('panel-body'));

    function evolutionTab(mon) {
        const {status, routes} = mon.evolution;
        return [
            friendshipBar(mon),
            status && el('p', {class: 'note', text: status}),
            routes.length && evolutions.draw(mon),
        ].filter(Boolean);
    }

    // What Evolve is about: the one that the player picked, or the only one that it can be.
    function evolutionInMind() {
        const {routes} = state.details.evolution;
        const possible = routes.filter((route) => route.now);
        const [only] = routes.length === 1 ? routes : possible.length === 1 ? possible : [];
        return routes.find((route) => route.id === state.picked) || only;
    }

    function paintEvolve() {
        const button = $('evolve');
        const {evolution, main, unusable} = state.details;
        const isShown = state.tab === 'evolution' && evolution.routes.length > 0;
        const route = isShown && evolutionInMind();
        const possible = isShown ? evolution.routes.filter(({now}) => now).length : 0;
        const canEvolve = route ? route.now : possible > 0;
        const name = route?.set_region ? 'Switch region' : route?.dex ? `Evolve into ${route.n}` : 'Evolve';
        button.classList.toggle('hidden', !isShown);
        button.classList.toggle('primary', canEvolve);
        button.setAttribute('aria-disabled', String(!canEvolve && !route?.set_region));
        button.firstElementChild.textContent = name;
        button.lastElementChild.textContent = route ? route.note : possible ? `${possible} are possible now` : 'None is possible yet';
        for (const row of document.querySelectorAll('[data-act="pick"]')) {
            const isPicked = Number(row.dataset.species) === route?.id;
            row.classList.toggle('chosen', isPicked);
            row.setAttribute('aria-pressed', String(isPicked));
        }
        // One main button at a time
        $('make-active').classList.toggle('primary', !canEvolve && (main || !unusable));
    }

    function pick(species) {
        state.picked = species === state.picked ? null : species;
        paintEvolve();
    }

    const evolveInto = (species) => act(state.details, 'evolve', species);

    function evolve() {
        const mon = state.details;
        const route = evolutionInMind();
        if (route?.set_region) call('openActiveRegion');
        else if (route?.now) evolveInto(route.id);
        else if (!route && mon.evolution.routes.some(({now}) => now)) {
            $('evolution-title').replaceChildren('What should ', ...nameNodes(mon.name, mon.shiny, mon.gift), ' become?');
            $('evolution-list').replaceChildren(...evolutions.choices(mon));
            $('evolution-picker').style.setProperty('--count', Math.min(4, mon.evolution.routes.length));
            openPopUp($('evolution-picker'), $('evolution-list').firstElementChild);
        }
    }

    function aboutTab(mon) {
        const {ability, nature, gift} = mon;
        const date = mon.caught && !Number.isNaN(+dateOf(mon.caught)) && dateOf(mon.caught).toLocaleDateString('en-US', {dateStyle: 'long'});
        // A value with a tip is a button, so that the keyboard can reach it.
        const facts = [
            ['Nature', nature.n],
            ['Ability', ability.n, ability.text],
            ['Friendship', number(mon.friendship.now)],
            ['Defeated', number(mon.defeated)],
            gift ? [gift.from ? 'Gift from' : 'Gift', gift.from || ago(mon.caught), date && `Opened on ${date}.`]
                : ['Caught', ago(mon.caught), date && `Caught on ${date}.`],
        ];
        return [
            el('dl', {class: 'facts'}, ...facts.map(([name, value, tip]) => el('div', {'data-tip': tip || undefined},
                el('dt', {text: name}),
                el('dd', {}, tip ? el('button', {'data-key': `fact-${name}`, 'aria-label': `${value}. ${tip}`, text: value}) : value))),
            // In small print, right under who gave it
            gift && el('div', {class: 'gift-id', 'data-tip': 'The ID of this gift. Copy it to show that the gift is real.'},
                el('dt', {class: 'sr-only', text: 'Gift ID'}),
                el('dd', {}, el('button', {'data-act': 'copy-gift-id', 'data-key': 'gift-id', text: gift.id})))),
            mon.text && entry(mon.text),
        ].filter(Boolean);
    }

    // Set like a line from a book. Its font has no Chinese, Japanese or Korean.
    const entry = (text, ...more) => el('p', {class: `entry px-book${/[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]/.test(text) ? ' upright' : ''}`}, text, ...more);

    // What the giver wrote. The present shows it only once.
    const noteTab = ({gift}) => [entry(gift.note, gift.from ? el('small', {text: `From ${gift.from}`}) : '')];

    const dateOf = (saved) => new Date(saved.replace(' ', 'T'));

    function ago(date) {
        const minutes = Math.max(0, Math.round((Date.now() - (date ? dateOf(date) : NaN)) / 60000));
        if (Number.isNaN(minutes)) return 'Unknown';
        for (const [size, unit] of [[525600, 'year'], [43200, 'month'], [1440, 'day'], [60, 'hour'], [1, 'minute']]) {
            const count = Math.floor(minutes / size);
            if (count) return `${count} ${unit}${count === 1 ? '' : 's'} ago`;
        }
        return 'Just now';
    }

    // ---------------- Actions ----------------
    // Do something to `mon`, the Pokémon that the button or the pop-up is about. Another
    // one can be open by now. One click, one request: ignore more until Python answers.
    async function act(mon, method, ...args) {
        if (state.busy || !mon) return null;
        state.busy = true;
        const answer = await call(method, mon.id, ...args);
        state.busy = false;
        if (answer.message) toast(sentence(answer.message, mon, answer.details?.name), !answer.ok);
        if (mon.id === state.details?.id) {
            if (answer.details?.ok) setDetails(answer.details);
            else if (!answer.ok) select(mon.id, true);  // It can be gone.
        }
        return answer;
    }

    const expected = (mon) => JSON.stringify(mon.moves.map((move) => move.m));

    async function release() {
        const mon = state.details;
        const text = mon.held ? `It leaves for good. Your bag gets its ${mon.held.n} back.` : 'It leaves for good.';
        if (!await confirm(['Release ', ...nameNodes(mon.name, mon.shiny, mon.gift), '?'], [text], 'Release')) return;
        // The keyboard goes to the one after it, or before the last one.
        const [list, slot] = [tiles(), slotFor(mon.id)];
        const at = list.indexOf(tileFor(mon.id));
        const next = at >= 0 && (list[at + 1] || list[at - 1])?.dataset.id;
        const answer = await act(mon, 'release');
        if (!answer?.ok) return;
        select(null, false, next || null);
        await loadBox({}, next || null);
        const place = slot && Number(slot.dataset.place);
        focusOn(slot ? slots()[place] || last(slots()) || tiles()[0] : tileFor(next) || tiles()[0]);
    }

    let answerConfirm = null;
    function confirm(title, text, action) {
        $('confirm-title').replaceChildren(...title);
        $('confirm-text').replaceChildren(...text);
        $('confirm-ok').textContent = action;
        openPopUp($('confirm'), $('confirm').querySelector('[data-close]'));
        return new Promise((done) => { answerConfirm = done; });
    }

    let renamed = null;

    function openRename() {
        renamed = state.details;
        const {species, nickname, shiny, gift} = renamed;
        $('rename-title').replaceChildren('Rename ', ...nameNodes(species, shiny, gift));
        $('nickname').value = nickname;
        $('nickname').placeholder = species;
        openPopUp($('rename-dialog'), $('nickname'));
        $('nickname').select();
    }

    // ---------------- Pop-ups ----------------
    let returnTo = null;
    const openPopUps = () => [...document.querySelectorAll('dialog[open]')];
    // They are about the Pokémon that was open when they opened.
    const closePopUps = () => openPopUps().forEach((popUp) => popUp.close());

    function openPopUp(popUp, focus) {
        tipFor(null);
        closeMenu();
        if (!document.querySelector('dialog[open]')) returnTo = document.activeElement?.closest?.('[data-key], [id]');
        // As tall as its list when it opens. A search doesn't make it smaller.
        const box = popUp.firstElementChild;
        box.style.height = '';
        popUp.showModal();
        if (box.querySelector('.picker-list')) box.style.height = `${box.offsetHeight}px`;
        focus.focus();
    }

    function onPopUpClosed(popUp) {
        if (popUp === $('confirm')) {
            answerConfirm?.(false);
            answerConfirm = null;
        }
        if (popUp === $('move-picker')) state.moves = null;
        if (popUp === $('item-picker')) state.items = null;
        if (document.querySelector('dialog[open]')) return;
        if (state.outdated && state.details) select(state.details.id, true);
        state.outdated = false;
        // The panel can have been drawn again in the meantime.
        const key = returnTo?.dataset.key;
        focusOn(key ? $('panel').querySelector(`[data-key="${CSS.escape(key)}"]`) : returnTo);
    }

    // ---------------- Move picker ----------------
    async function openMoves(slot) {
        const mon = state.details;
        const choices = await call('getMoveChoices', mon.id);
        if (!choices.ok || state.details?.id !== mon.id) {
            toast(choices.message || 'Its moves could not be loaded.', true);
            return;
        }
        const old = mon.moves[slot];
        state.moves = {mon, slot, old, ...choices, source: 'level', sort: 'n', up: true};
        $('move-title').replaceChildren(...(old ? [`Replace ${old.n}`] : ['Teach ', ...nameNodes(mon.name, mon.shiny, mon.gift), ' a move']));
        $('move-search').value = '';
        $('forget-move').classList.toggle('hidden', !old);
        $('forget-move').disabled = mon.moves.length < 2;
        paintMoves();
        help('move-picker', old ? `${old.n}: ${old.text}` : '');
        openPopUp($('move-picker'), $('move-search'));
    }

    const help = (popUp, text) => { $(popUp).querySelector('.picker-help').textContent = text; };

    function paintMoves() {
        const {mon, source, sort, up, tm_note: note} = state.moves;
        for (const tab of document.querySelectorAll('[data-source]')) tab.setAttribute('aria-current', String(tab.dataset.source === source));
        $('move-picker').querySelector('thead tr').replaceChildren(...COLUMNS.map(([key, name], i) => el('th', {
            class: i > 2 && 'number', 'aria-sort': sort === key && (up ? 'ascending' : 'descending'),
        }, el('button', {'data-sort': key, text: name}))));

        const known = new Set(mon.moves.map((move) => move.id));
        const query = $('move-search').value.trim().toLowerCase();
        const all = state.moves[source];
        const value = (move) => move[sort] ?? (sort === 'accuracy' ? 101 : 0);  // A move without accuracy never misses.
        const found = all.filter((move) => `${move.n} ${move.tn} ${move.t}`.toLowerCase().includes(query)).sort((a, b) => (
            (typeof value(a) === 'string' ? value(a).localeCompare(value(b)) : value(a) - value(b)) * (up ? 1 : -1) || a.n.localeCompare(b.n)
        ));
        $('move-list').replaceChildren(...found.map((move) => {
            const isKnown = known.has(move.id);
            return el('tr', {class: 'px-row', 'data-move': move.id, 'aria-disabled': isKnown && 'true'},
                el('td', {}, el('button', {class: 'px-name', tabindex: '-1'}, move.n, isKnown && el('span', {class: 'px-tag', text: 'Known'}))),
                el('td', {}, typeLabel(move.t, move.tn)), el('td', {text: move.class}),
                ...[move.power ?? '—', move.accuracy ?? '—', move.pp].map((text) => el('td', {class: 'number', text: String(text)})));
        }));
        const first = $('move-list').querySelector('.px-name');
        if (first) first.tabIndex = 0;
        $('move-picker').querySelector('table').classList.toggle('hidden', !found.length);
        const empty = $('move-picker').querySelector('.picker-empty');
        empty.classList.toggle('hidden', found.length > 0);
        empty.replaceChildren(...sentence(all.length ? 'No moves match.' : (source === 'tms' && note) || 'It has no moves to learn here.', mon));
        $('move-picker').querySelector('.picker-list').scrollTop = 0;
    }

    const choiceFor = (id) => [...state.moves.level, ...state.moves.tms].find((move) => move.id === id);

    // The player can put most moves back from this list. Ask before one is lost for good.
    async function mayForget({mon, old, again}, action) {
        if (!old || again.includes(old.id)) return true;
        return confirm([`Forget ${old.n}?`], [...nameNodes(mon.name, mon.shiny, mon.gift), ` can't learn ${old.n} again.`], action);
    }

    async function teach(id) {
        const {mon, slot} = state.moves;
        const move = choiceFor(id);
        if (mon.moves.some((known) => known.id === id) || !await mayForget(state.moves, `Teach ${move.n}`)) return;
        $('move-picker').close();
        act(mon, 'teachMove', slot, move.m, expected(mon));
    }

    async function forget() {
        const {mon, slot} = state.moves;
        if (!await mayForget(state.moves, 'Forget')) return;
        $('move-picker').close();
        act(mon, 'forgetMove', slot, expected(mon));
    }

    // ---------------- Item picker ----------------
    async function openItems(mon = state.details) {
        const answer = await call('getItemChoices');
        if (!answer.ok) {
            toast(answer.message || 'Your bag could not be loaded.', true);
            return;
        }
        state.items = {mon, list: answer.items};
        $('item-title').replaceChildren('Give ', ...nameNodes(mon.name, mon.shiny, mon.gift), ' an item');
        $('item-search').value = '';
        $('take-item').classList.toggle('hidden', !mon.held);
        $('take-item').textContent = mon.held ? `Take back ${mon.held.n}` : '';
        paintItems();
        help('item-picker', '');
        openPopUp($('item-picker'), $('item-search'));
    }

    function paintItems() {
        const query = $('item-search').value.trim().toLowerCase();
        const found = state.items.list.filter((item) => `${item.n} ${item.item.replace(/-/g, ' ')}`.toLowerCase().includes(query));
        $('item-list').replaceChildren(...found.map((item, i) => {
            const image = el('img', {alt: ''});
            setSprite(image, item.sprite);
            return el('button', {class: 'item px-tile', 'data-item': item.item, tabindex: i ? '-1' : '0', 'aria-disabled': item.blocked && 'true'},
                image, el('span', {text: item.n}), el('span', {class: 'value', text: `×${item.count}`}));
        }));
        const empty = $('item-picker').querySelector('.picker-empty');
        empty.classList.toggle('hidden', found.length > 0);
        empty.textContent = state.items.list.length ? 'No items match.' : 'You have nothing that a Pokémon can hold. The Mart sells some.';
    }

    function give(name) {
        const {mon, list} = state.items;
        if (list.find((item) => item.item === name)?.blocked) return;
        $('item-picker').close();
        act(mon, 'giveItem', name).then(refresh);
    }

    // What the row or tile under the cursor is
    function explain(target) {
        const row = target.closest?.('[data-move]');
        if (row && state.moves) {
            const move = choiceFor(row.dataset.move);
            for (const other of $('move-list').children) other.classList.toggle('current', other === row);
            help('move-picker', move.text || move.n);
        }
        const tile = target.closest?.('[data-item]');
        if (tile && state.items) {
            const item = state.items.list.find(({item: name}) => name === tile.dataset.item);
            help('item-picker', item.blocked || item.text || item.n);
        }
    }

    // ---------------- Commands ----------------
    // A right click on a Pokémon has the quick ones, without opening its details.
    let commands = null;

    async function openCommands(tile, x, y) {
        closeMenu();
        tipFor(null);
        // A damaged member has no details, and leaving the team is all it can do.
        const {id} = tile.dataset;
        const mon = tile.matches('.damaged') ? {ok: true, id, name: 'Unreadable', damaged: true} : await call('getDetails', id);
        if (!mon.ok || mon.id !== tile.dataset.id) return;
        tile.setAttribute('aria-expanded', 'true');
        commands = {
            tile,
            id: mon.id,
            list: mon.damaged ? [['Remove from team', () => toggleTeam({...mon, team: true})]] : [
                !mon.main && !mon.unusable && ['Make active', () => act(mon, 'makeActive').then(refresh)],
                mon.team && ['Remove from team', () => toggleTeam(mon)],
                mon.team === false && !mon.unusable && ['Add to team', () => toggleTeam(mon)],
                [mon.favorite ? 'Remove from favorites' : 'Add to favorites', () => toggleFavorite(mon)],
                [mon.held ? 'Change item' : 'Give an item', () => openItems(mon)],
                mon.held && [`Take back ${mon.held.n}`, () => act(mon, 'takeItem').then(refresh)],
            ].filter(Boolean),
        };
        const menu = $('menu');
        menu.setAttribute('aria-label', mon.name);
        menu.replaceChildren(...commands.list.map(([text], i) => el('button', {class: 'px-nav', role: 'menuitem', 'data-command': String(i), text})));
        menu.classList.remove('hidden');
        const box = tile.getBoundingClientRect();
        const {width, height} = menu.getBoundingClientRect();
        const left = x ?? box.right - 8;
        const top = y ?? box.top + 8;
        menu.style.left = `${Math.round(Math.max(8, Math.min(left, innerWidth - width - 8)))}px`;
        menu.style.top = `${Math.round(Math.max(8, Math.min(top, innerHeight - height - 8)))}px`;
        menu.firstElementChild.focus();
    }

    function closeMenu() {
        if (!commands) return;
        const {tile} = commands;
        commands = null;
        tile.removeAttribute('aria-expanded');
        $('menu').classList.add('hidden');
        if ($('menu').contains(document.activeElement) || document.activeElement === document.body) focusOn(tile);
    }

    const refresh = () => loadBox();

    // ---------------- Drag and drop ----------------
    // With the mouse, from a box to the team, in the team, and back to the box. These are
    // pointer events, as the drag and drop of the browser looks different on each system.
    let drag = null;  // {mon, isMember, x, y, ghost, target}. Without a ghost it can still be a click.
    let dropped = false;  // Letting go is no click then, also after Escape.

    function startDrag(e) {
        const tile = e.target.closest('.mon:not(.vacant), .slot:not(:disabled)');
        if (!tile || e.button || e.pointerType === 'touch' || state.busy) return;
        const isMember = tile.matches('.slot');
        const mon = isMember ? state.page.team[tile.dataset.place] : state.page.pokemon[tile.dataset.slot];
        if (mon) drag = {mon, isMember, x: e.clientX, y: e.clientY, ghost: null, target: null};
    }

    // The place in the team under the mouse. For a member also a Pokémon in the box, to
    // change places with it, or else the box itself, to leave the team.
    function dropTarget({clientX, clientY}) {
        const part = document.elementFromPoint(clientX, clientY);
        const slot = part?.closest('.slot');
        if (slot) return slot.dataset.id === drag.mon.id ? null : slot;
        const main = drag.isMember && part?.closest('.main-content');
        if (!main) return null;
        // Between two tiles it is one of them, or a near miss would take the member off the team.
        return part.closest('.mon') || tiles().find((tile) => {
            const {left, right, top, bottom} = tile.getBoundingClientRect();
            return clientX > left - 8 && clientX < right + 8 && clientY > top - 8 && clientY < bottom + 8;
        }) || main;
    }

    function moveDrag(e) {
        if (!drag) return;
        if (!(e.buttons & 1)) return endDrag();  // It was let go outside the window.
        if (!drag.ghost) {
            if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;
            closeMenu();
            tipFor(null);
            const image = el('img', {alt: '', src: drag.mon.sprite || NO_SPRITE});
            drag.ghost = el('div', {id: 'ghost', 'aria-hidden': 'true'}, image, el('span', {class: 'px-box', text: drag.mon.n}));
            document.body.append(drag.ghost);
            document.body.classList.add('dragging');
            markDragged();
            if (!drag) return;  // It has left the box since the press.
            // Without this, an empty place is a button that is off and hides the mouse. The
            // tile can get another Pokémon on the way, but the page stays.
            $('page').setPointerCapture(e.pointerId);
            drag.pointer = e.pointerId;
        }
        drag.ghost.style.transform = `translate(${e.clientX}px, ${e.clientY}px) translate(-50%, -50%)`;
        const target = dropTarget(e);
        drag.targetId = target?.dataset.id;
        if (target === drag.target) return;
        drag.target?.classList.remove('drop');
        target?.classList.add('drop');
        drag.target = target;
    }

    // The box and the team can be painted again on the way. Without the Pokémon it ends.
    function markDragged() {
        if (!drag?.ghost) return;
        const tile = drag.isMember ? slotFor(drag.mon.id) : tileFor(drag.mon.id);
        for (const part of document.querySelectorAll('.dragged')) part.classList.toggle('dragged', part === tile);
        tile?.classList.add('dragged');
        if (!tile) endDrag();
    }

    function endDrag() {
        if (!drag) return;
        dropped = Boolean(drag.ghost);
        // Or the next click goes to the page and not to what is under the mouse.
        if (drag.ghost && $('page').hasPointerCapture(drag.pointer)) $('page').releasePointerCapture(drag.pointer);
        drag.ghost?.remove();
        drag.target?.classList.remove('drop');
        document.querySelector('.dragged')?.classList.remove('dragged');
        document.body.classList.remove('dragging');
        drag = null;
    }

    async function drop(e) {
        setTimeout(() => { dropped = false; });  // The click comes before that.
        if (!drag) return;
        const {mon, ghost} = drag;
        const target = ghost && dropTarget(e);
        // A catch can put another Pokémon under the mouse just before that.
        const isFramed = target === drag.target && target?.dataset.id === drag.targetId;
        endDrag();
        if (!target || !isFramed) return;
        // For the messages, which have its name in foil.
        const named = (one) => ({...one, name: one.n, shiny: one.s, gift: one.g});
        const ids = state.page.team.map(({id}) => id);
        if (target.matches('.main-content')) {
            const member = named(mon);
            await act(member, 'removeFromTeam');
        } else {
            // In the box, that one comes to the place of the member.
            const isTile = target.matches('.mon');
            const comes = named(isTile ? state.page.pokemon[target.dataset.slot] : mon);
            const place = isTile ? ids.indexOf(mon.id) : Number(target.dataset.place);
            await act(comes, 'placeInTeam', place, JSON.stringify(ids));
        }
        refresh();
    }

    function bindDrag() {
        // Another press means that the last one has ended, also if the page didn't hear of it.
        document.addEventListener('pointerdown', endDrag, true);
        // Not with the one above: if the page missed the end of a press, the next has no pointerdown.
        document.addEventListener('mousedown', () => { dropped = false; }, true);
        document.addEventListener('contextmenu', (e) => {
            if (!drag?.ghost) return;
            e.preventDefault();
            e.stopPropagation();
        }, true);
        document.addEventListener('visibilitychange', endDrag);
        for (const list of [$('box'), $('slots')]) {
            list.addEventListener('pointerdown', startDrag);
            list.addEventListener('dragstart', (e) => e.preventDefault());  // Of a picture
        }
        document.addEventListener('pointermove', moveDrag);
        document.addEventListener('pointerup', drop);
        document.addEventListener('pointercancel', endDrag);
        addEventListener('blur', endDrag);
        document.addEventListener('click', (e) => {
            if (!dropped || !e.detail) return;  // The keyboard's clicks have no detail.
            dropped = false;
            e.preventDefault();
            e.stopPropagation();
        }, true);
        document.addEventListener('keydown', (e) => {
            if (!drag?.ghost) return;
            e.preventDefault();
            e.stopPropagation();
            if (e.key === 'Escape') endDrag();
        }, true);
    }

    const toggleTeam = (mon) => (mon.team ? act(mon, 'removeFromTeam') : act(mon, 'addToTeam')).then(refresh);
    const toggleFavorite = (mon) => act(mon, 'setFavorite', !mon.favorite).then(refresh);

    const ACTIONS = {
        move: ({slot}) => openMoves(Number(slot)),
        lock: ({slot}) => {
            const move = state.details.moves[slot];
            act(state.details, 'lockMove', move.m, !move.locked);
        },
        'take-back': () => act(state.details, 'takeBack', expected(state.details)),
        pick: ({species}) => pick(Number(species)),
        'copy-gift-id': () => act(state.details, 'copyGiftId'),
        chart: (_, target) => turnChart(target.closest('.previous') ? -1 : 1),
    };

    // ---------------- Tips ----------------
    // The page draws these, because the system would draw a title its own way.
    let tipped = null;  // The part whose tip is open, or opens in a moment
    let tipTimer = null;

    function tipFor(part) {
        if (!part?.dataset.tip) part = null;
        if (part === tipped) return;
        clearTimeout(tipTimer);
        if (tipped?.dataset.tipOnce) {
            delete tipped.dataset.tip;
            delete tipped.dataset.tipOnce;
        }
        tipped = part;
        $('tip').classList.add('hidden');
        if (part) tipTimer = setTimeout(openTip, TIP_DELAY);
    }

    // For a part that has no tip until it is clicked. It stays while the mouse or the focus does.
    function tipNow(part, text) {
        tipFor(null);
        Object.assign(part.dataset, {tip: text, tipOnce: 'true'});
        tipped = part;
        openTip();
    }

    // As wide as its longest line, so that both sides have the same space.
    function fitTip(box) {
        box.style.width = '';
        const words = document.createRange();
        words.selectNodeContents(box);
        const {left, width} = words.getBoundingClientRect();
        box.style.width = `${Math.ceil(width + 2 * (left - box.getBoundingClientRect().left))}px`;
    }

    // Above the part, or below it when there is no room.
    function openTip() {
        if (!tipped?.isConnected) return tipFor(null);
        const box = $('tip');
        // The tip of a tile starts with the name if it has no room for that.
        const foil = tipped.querySelector('.name :is(.px-shiny, .px-gift)');
        const [first, ...rest] = tipped.dataset.tip.split('\n');
        box.replaceChildren(first === foil?.lastChild.textContent ? foil.cloneNode(true) : first, ...rest.map((line) => `\n${line}`));
        box.classList.remove('hidden');
        fitTip(box);
        const part = tipped.getBoundingClientRect();
        const {width, height} = box.getBoundingClientRect();
        const left = (part.left + part.right - width) / 2;
        const top = part.top - height - 6;
        box.style.left = `${Math.round(Math.max(8, Math.min(left, innerWidth - width - 8)))}px`;
        box.style.top = `${Math.round(top >= 8 ? top : part.bottom + 6)}px`;
        return undefined;
    }

    // ---------------- Keyboard ----------------
    // The gold frame of a tile waits for an arrow key or Tab, and goes with the next click.
    const showGoldFrame = (shown) => document.documentElement.toggleAttribute('data-mouse', !shown);

    function onAnyKey({key, metaKey, ctrlKey, altKey}) {
        if (!metaKey && !ctrlKey && !altKey && (key === 'Tab' || key.startsWith('Arrow'))) showGoldFrame(true);
    }

    function focusOn(target) {
        if (!target?.getClientRects().length) return false;
        target.focus({preventScroll: true});
        target.scrollIntoView({block: 'nearest', inline: 'nearest'});
        return true;
    }

    // Move to the closest control in the direction of the arrow, like a D-pad. In a list
    // or a box, its own rows and columns come first.
    function step(key) {
        const [dx, dy] = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[key];
        const scope = last(openPopUps()) || (document.body.classList.contains('filters-open') ? $('filters') : $('page'));
        const active = document.activeElement;
        // A click beside the controls of a pop-up gives the focus to the pop-up itself.
        const from = active !== scope && scope.contains(active) ? active : null;
        if (!from) return scope === $('page') && !document.querySelector('.main-content').inert
            ? tileFor(state.details?.id) || tiles()[0] || scope.querySelector('button')
            : scope.querySelector('select, input, button:not(:disabled)');
        const start = from.getBoundingClientRect();
        const closest = (controls) => {
            let best = null;
            for (const control of controls) {
                if (control === from) continue;
                const box = control.getBoundingClientRect();
                if (!box.width) continue;
                const ahead = dx ? (dx > 0 ? box.left - start.right : start.left - box.right) : (dy > 0 ? box.top - start.bottom : start.top - box.bottom);
                if (ahead < -4) continue;
                // Distance to the side only counts where the two do not overlap. Rows that
                // touch are not side by side.
                const aside = dx
                    ? Math.max(0, box.top - start.bottom + 4, start.top - box.bottom + 4)
                    : Math.max(0, box.left - start.right + 4, start.left - box.right + 4);
                const center = dx ? Math.abs(box.top + box.bottom - start.top - start.bottom) : Math.abs(box.left + box.right - start.left - start.right);
                const cost = ahead + aside * 4 + center / 20;
                if (!best || cost < best.cost) best = {control, cost, aside};
            }
            return best;
        };
        const group = ['.mon:not(.vacant)', '#move-list .px-name', '.item'].find((name) => from.matches(name));
        if (group) {
            const near = closest(scope.querySelectorAll(group));
            if (near && (dy || !near.aside)) return near.control;
        }
        const controls = [...scope.querySelectorAll('button:not(:disabled), select, input')].filter((control) => (
            isVisible(control) && !control.closest('[inert]')
            // One way into the box, the lists and the tabs: the current one.
            && (control.tabIndex >= 0 || !control.matches('.mon, #move-list .px-name, .item'))
            && (from.matches('.px-tab') || !control.matches('.px-tab[aria-current="false"]'))
        ));
        return closest(controls)?.control;
    }

    function onArrow(event) {
        const {key, target} = event;
        // Left and right move inside the text.
        if (target.matches('input') && ['ArrowLeft', 'ArrowRight'].includes(key)) return;
        event.preventDefault();
        if (target.matches('.px-stepper') && (key === 'ArrowLeft' || key === 'ArrowRight')) {
            target.querySelector(key === 'ArrowLeft' ? '.previous' : '.next').click();
            return;
        }
        const next = step(key);
        // Read on to the end of a long tab before the cursor leaves it.
        const body = $('panel-body');
        if ((key === 'ArrowDown' || key === 'ArrowUp') && (body.contains(target) || target.matches('[data-tab]')) && !body.contains(next)) {
            const hidden = key === 'ArrowDown' ? body.scrollHeight - body.clientHeight - body.scrollTop : body.scrollTop;
            if (hidden > 1) {
                body.scrollBy({top: key === 'ArrowDown' ? 56 : -56});
                return;
            }
        }
        if (!next) return;
        if (next.matches('.px-tab') && target.matches('.px-tab')) next.click();
        focusOn(next);
        // An open panel shows the Pokémon under the cursor, as in the games.
        if (next.matches('.mon, .slot') && state.details && !isNarrow()) choose(next);
    }

    function onKeyDown(event) {
        if (event.defaultPrevented || event.isComposing || event.metaKey || event.ctrlKey || event.altKey) return;
        if (!$('nav-menu').classList.contains('hidden')) return;
        const {key} = event;
        const target = document.activeElement;
        // Holding Enter must not teach, give or release again and again.
        if (event.repeat && (key === 'Enter' || key === ' ') && target.matches('button')) {
            event.preventDefault();
            return;
        }
        if (commands) {
            const items = [...$('menu').children];
            const at = items.indexOf(target);
            const next = {ArrowDown: items[(at + 1) % items.length], ArrowUp: items[(Math.max(at, 0) + items.length - 1) % items.length], Home: items[0], End: last(items)}[key];
            if (key === 'Enter' || key === ' ') return;  // The button does it.
            event.preventDefault();
            if (key === 'Escape' || key === 'Tab') closeMenu();
            else next?.focus();
            return;
        }
        const popUp = last(openPopUps());
        if (key === 'Escape') {
            if (popUp) popUp.close();
            else if (document.body.classList.contains('filters-open')) toggleFilters(false);
            else if (target === $('search') && state.query.search) setSearch('');
            else if (state.details) closePanel();
            else return;  // The window closes.
            event.preventDefault();
        } else if (key.startsWith('Arrow')) {
            onArrow(event);
        } else if (key === 'Enter' && popUp && target.matches('#move-search, #item-search')) {
            event.preventDefault();
            showGoldFrame(true);  // Or nothing shows which item the next Enter gives.
            focusOn(popUp.querySelector('#move-list .px-name, .item'));
        } else if (!popUp && key === '/' && target !== $('search')) {
            event.preventDefault();
            $('search').focus();
            $('search').select();
        } else if (!popUp && (key === 'PageDown' || key === 'PageUp') && !document.querySelector('.main-content').inert) {
            event.preventDefault();
            if (target.matches('.mon')) $('box').dataset.focus = 'true';
            flip(key === 'PageDown' ? 1 : -1);
        } else if (!popUp && (key === 'ContextMenu' || (key === 'F10' && event.shiftKey)) && target.matches('.mon, .slot')) {
            event.preventDefault();
            openCommands(target);
        }
    }

    // ---------------- Wiring ----------------
    function setSearch(text) {
        if ($('search').value !== text) $('search').value = text;
        filter({search: text.trim()});
    }

    // Under the funnel, or as far up as a low window needs.
    function placeFilters() {
        if (!document.body.classList.contains('filters-open')) return;
        const {left, bottom} = $('open-filters').getBoundingClientRect();
        const {offsetWidth: width, offsetHeight: height, style} = $('filters');
        style.left = `${Math.round(Math.max(8, Math.min(left, innerWidth - width - 8)))}px`;
        style.top = `${Math.round(Math.max(8, Math.min(bottom + 4, innerHeight - height - 8)))}px`;
    }

    function toggleFilters(open, focus = true) {
        document.body.classList.toggle('filters-open', open);
        $('filters').classList.toggle('hidden', !open);
        $('open-filters').setAttribute('aria-expanded', String(open));
        // A narrow window has no other place for the time and the count.
        (open && isNarrow() ? $('filters') : document.querySelector('.sidebar')).append(document.querySelector('.sidebar-actions'));
        paintClock();  // The sky is as wide as its place.
        placeFilters();
        tipFor(null);
        if (!focus) return;
        if (open) focusOn($('sort'));
        else focusOn($('open-filters'));
    }

    function fillSelect(select, choices) {
        select.replaceChildren(...choices.map(([value, name]) => new Option(name, value)));
    }

    function bindUI() {
        // In a narrow window the details open over the box, and a pop-up opens under the
        // mouse everywhere. So the second half of a double click only counts on the same part as
        // the first. The part can be a new element by then. The keyboard has no `detail`.
        const partOf = (target) => {
            const part = target.closest('button, [data-act], [data-move]');
            return part && JSON.stringify([part.id, part.closest('dialog')?.id, {...part.dataset, tip: ''}]);
        };
        let started = null;
        for (const type of ['mousedown', 'click']) {
            document.addEventListener(type, (e) => {
                const part = partOf(e.target);
                if (e.detail < 2) {
                    if (type === 'mousedown') started = part;
                } else if (part !== started) {
                    e.preventDefault();
                    e.stopPropagation();
                }
            }, true);
        }

        fillSelect($('sort'), Object.entries(SORTS).map(([key, {name}]) => [key, name]));
        fillSelect($('type'), [['', 'All types'], ...TYPES.map((type) => [type, type])]);
        fillSelect($('gen'), [['0', 'All generations'], ...Array.from({length: 9}, (_, i) => [String(i + 1), `Generation ${i + 1}`])]);
        fillSelect($('tier'), [['', 'All tiers'], ...TIERS.map((tier) => [tier, tier])]);

        const byChange = (id, change) => $(id).addEventListener('change', (e) => filter(change(e.target.value)));
        // Names read from A to Z, and everything else from the top.
        byChange('sort', (sort) => ({sort, descending: sort !== 'name'}));
        byChange('type', (type) => ({type}));
        byChange('gen', (gen) => ({gen: Number(gen)}));
        byChange('tier', (tier) => ({tier}));
        const onClick = (id, action) => $(id).addEventListener('click', action);
        onClick('order', () => filter({descending: !state.query.descending}));
        for (const button of document.querySelectorAll('[data-filter]')) {
            button.addEventListener('click', () => filter({[button.dataset.filter]: !state.query[button.dataset.filter]}));
        }
        onClick('clear-filters', clearFilters);
        $('empty').querySelector('button').addEventListener('click', clearFilters);
        onClick('join-discord', joinDiscord);
        onClick('still', toggleStill);
        onClick('open-filters', () => toggleFilters(!document.body.classList.contains('filters-open')));

        let searchTimer = null;
        $('search').addEventListener('input', (e) => {
            clearTimeout(searchTimer);
            searchTimer = setTimeout(() => setSearch(e.target.value), 150);
        });
        onClick('clear-search', () => { setSearch(''); $('search').focus(); });
        onClick('previous-box', () => flip(-1));
        onClick('next-box', () => flip(1));

        // One turn of the wheel or one swipe is one box. A trackpad goes on after the
        // fingers have left it, always slower. So the next box needs a pause, the other
        // direction or more speed. A wheel moves in large steps of the same size.
        let last = {time: 0, delta: 0};
        let turned = 0;
        $('box').parentElement.addEventListener('wheel', (e) => {
            const list = e.currentTarget;
            if (list.scrollHeight > list.clientHeight + 2 || Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
            const now = performance.now();
            const [size, before] = [Math.abs(e.deltaY), Math.abs(last.delta)];
            const again = now - last.time > 160 || e.deltaY * last.delta < 0
                || (now - turned > 120 && size >= 100 && size === before)
                || (now - turned > 300 && size > 1.5 * before && size > 20);
            if (again && size > 3) {
                turned = now;
                flip(e.deltaY > 0 ? 1 : -1);
            }
            last = {time: now, delta: e.deltaY};
        }, {passive: true});

        $('box').addEventListener('click', (e) => {
            const tile = e.target.closest('.mon');
            if (tile) choose(tile);
        });
        $('slots').addEventListener('click', (e) => {
            const slot = e.target.closest('.slot');
            if (slot?.matches('.damaged')) openCommands(slot);  // It has no details to show.
            else if (slot) choose(slot);
        });
        bindDrag();
        $('slots').addEventListener('focusin', (e) => enterTeamAt(e.target.closest('.slot')));
        for (const list of [$('box'), $('slots')]) {
            list.addEventListener('contextmenu', (e) => {
                const tile = e.target.closest('.mon, .slot:not(:disabled)');
                e.preventDefault();
                if (tile) openCommands(tile, e.clientX, e.clientY);
            });
        }
        $('box').addEventListener('focusin', (e) => {
            const tile = e.target.closest('.mon');
            if (tile) for (const other of $('box').children) other.tabIndex = other === tile ? 0 : -1;
        });

        onClick('close-panel', closePanel);
        onClick('favorite', () => toggleFavorite(state.details));
        for (const tab of document.querySelectorAll('[data-tab]')) {
            tab.addEventListener('click', () => {
                state.tab = tab.dataset.tab;
                paintPanel();
                $('panel-body').scrollTop = 0;
            });
        }
        $('panel-body').addEventListener('click', (e) => {
            const target = e.target.closest('[data-act]');
            if (target) ACTIONS[target.dataset.act](target.dataset, e.target);
        });
        onClick('evolve', evolve);
        onClick('make-active', ({currentTarget: button}) => {
            const {unusable} = state.details;
            if (unusable) {
                tipNow(button, inLines(unusable));
                rattle($('pc-picture'));
            } else act(state.details, 'makeActive').then(refresh);
        });
        onClick('held-item', () => openItems());
        onClick('rename', openRename);
        onClick('trade', () => state.details.kept || act(state.details, 'trade'));
        onClick('release', release);
        $('pc-sprite').addEventListener('load', fitPortrait);
        addEventListener('resize', () => {
            fitPortrait();
            fitTiles();
            fitSlots();
            placeFilters();
            fitChart();
            fitEntry();
            fitEvolutions();
            fitSearch();
            paintClock();
            fitBox();
        });
        matchMedia('(max-width: 760px)').addEventListener('change', (e) => {
            if (document.body.classList.contains('filters-open')) toggleFilters(false);
            const inPanel = $('panel').contains(document.activeElement);
            // The details would cover the box, which the player didn't ask for. But one who
            // is in the middle of a pop-up about them goes on with it.
            if (e.matches && !openPopUps().length) {
                if (inPanel) closePanel();
                else select(null);
            }
            coverBox();
        });

        $('menu').addEventListener('click', (e) => {
            const command = commands?.list[e.target.closest('[data-command]')?.dataset.command];
            closeMenu();
            command?.[1]();
        });

        // Pop-ups
        for (const popUp of document.querySelectorAll('dialog')) {
            // A click on the shade closes it. Letting go of the mouse out there after
            // selecting text does not.
            let pressed = null;
            popUp.addEventListener('pointerdown', (e) => { pressed = e.target; });
            popUp.addEventListener('click', (e) => {
                if ((e.target === popUp && pressed === popUp) || e.target.closest('[data-close]')) popUp.close();
            });
            popUp.addEventListener('close', () => onPopUpClosed(popUp));
        }
        onClick('confirm-ok', () => {
            const done = answerConfirm;
            answerConfirm = null;
            $('confirm').close();
            done?.(true);
        });
        $('rename-dialog').querySelector('form').addEventListener('submit', () => act(renamed, 'rename', $('nickname').value).then(refresh));
        $('move-search').addEventListener('input', paintMoves);
        $('move-picker').addEventListener('click', (e) => {
            const {source} = e.target.closest('[data-source]')?.dataset || {};
            const {sort} = e.target.closest('[data-sort]')?.dataset || {};
            const {move} = e.target.closest('[data-move]')?.dataset || {};
            if (source) Object.assign(state.moves, {source});
            // Numbers are more use from the top, and names from A.
            else if (sort) Object.assign(state.moves, {sort, up: sort === state.moves.sort ? !state.moves.up : ['n', 'tn', 'class'].includes(sort)});
            else if (move) return void teach(move);
            else return undefined;
            paintMoves();
            if (sort) $('move-picker').querySelector(`[data-sort="${sort}"]`).focus();
            return undefined;
        });
        onClick('forget-move', forget);
        $('item-search').addEventListener('input', paintItems);
        $('item-list').addEventListener('click', (e) => {
            const tile = e.target.closest('[data-item]');
            if (tile) give(tile.dataset.item);
        });
        $('evolution-list').addEventListener('click', (e) => {
            const tile = e.target.closest('[data-choice]');
            if (!tile || tile.getAttribute('aria-disabled')) return;
            $('evolution-picker').close();
            state.picked = Number(tile.dataset.choice);
            paintEvolve();
            evolveInto(state.picked);
        });
        onClick('take-item', () => {
            const {mon} = state.items;
            $('item-picker').close();
            act(mon, 'takeItem').then(refresh);
        });

        // One cursor for the mouse and the keyboard
        let inPlace = null;  // The tile or the large picture under them
        const point = (e) => {
            const place = e.target.closest?.('.mon, #pc-picture');
            if (place !== inPlace) rattle(inPlace = place);
            const row = e.target.closest?.('.move, .item, [data-move]');
            for (const other of document.querySelectorAll('.move.current')) other.classList.toggle('current', other === row);
            if (row?.matches('.move')) row.classList.add('current');
            explain(e.target);
            tipFor(commands ? null : e.target.closest?.('[data-tip]'));
            const command = e.target.closest?.('#menu button');
            for (const other of $('menu').children) other.classList.toggle('current', other === command);
            if (command !== document.activeElement) command?.focus();
        };
        document.addEventListener('pointermove', (e) => {
            if (e.pointerType === 'mouse' && !e.buttons) point(e);
        });
        document.addEventListener('focusin', point);
        // The keyboard can leave the filters, with Tab or a slash. They don't stay open behind it.
        document.addEventListener('focusin', (e) => {
            if (!e.target.closest('#filters, #open-filters, .px-menu') && document.body.classList.contains('filters-open')) toggleFilters(false, false);
        });
        document.documentElement.addEventListener('pointerleave', () => tipFor(null));
        document.addEventListener('mousedown', (e) => {
            if (!$('menu').contains(e.target)) closeMenu();
            if (!e.target.closest('#filters, #open-filters, .px-menu') && document.body.classList.contains('filters-open')) toggleFilters(false);
            tipFor(null);
        });
        addEventListener('resize', closeMenu);
        // The shell keeps this page while the player is on another one.
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) return;
            closeMenu();
            showGoldFrame(false);
        });
        document.addEventListener('keydown', onKeyDown);
        // An open dropdown keeps its arrow keys to itself (pixel-menu.js).
        showGoldFrame(false);
        document.addEventListener('keydown', onAnyKey, true);
        document.addEventListener('mousedown', () => showGoldFrame(false), true);

        // The day goes on while the page is open.
        setInterval(async () => {
            if (document.hidden || !state.clock?.time) return;
            const before = state.clock.period;
            const clock = await call('getClock');
            if (!clock?.time) return;
            paintClock(clock);
            // Other Pokémon are ready to evolve now.
            if (clock.period !== before) window.liveRefreshPc();
        }, 60000);
    }

    // ---------------- Calls from Python ----------------
    // On every visit. The box, the filters and the chosen Pokémon stay as they were,
    // unless `show` asks for one, such as a Pokémon that just evolved.
    let visit = null;  // Asked for before the channel was ready

    window.initializePc = async function (request) {
        if (!bridge) {
            visit = request;
            return;
        }
        const {show = null} = request || {};
        closeMenu();
        await loadBox({}, show);
        if (show || wanted) await select(show || wanted, true);
        if (!show) return;
        if (document.activeElement.matches('.mon, .slot')) focusOn(tileFor(show) || slotFor(show));
    };

    // Something changed while the page is open: a catch, XP, a trade.
    window.liveRefreshPc = function () {
        if (state.busy) return;
        loadBox();
        // The open pop-up is about the details as they are. Read them again after it.
        if (openPopUps().length) state.outdated = true;
        else if (wanted) select(wanted, true);
    };

    // The spots of a Spinda were painted, so its picture has another address now.
    window.refreshPcSprites = () => window.liveRefreshPc();

    document.addEventListener('DOMContentLoaded', () => {
        bindUI();
        paintFilters();
        if (typeof qt === 'undefined' || !qt.webChannelTransport) return;
        new QWebChannel(qt.webChannelTransport, (channel) => {
            bridge = channel.objects.pc;
            // One channel per page, so the menu uses this one.
            window.wireNavSwitcher?.(channel.objects.nav);
            window.initializePc(visit);
        });
    });
})();
