// Items: today's shop and the player's bag, with the same search, categories
// and tiles. Talks to Python over QWebChannel (window.bridge) to buy, reroll
// and use items. Python pushes fresh data after every action.

(function () {
    'use strict';

    // The two lists. They head the sidebar, and the categories open under one.
    const VIEWS = [
        {id: 'in_shop', label: 'In Shop Today', short: 'Shop', icon: 'nugget'},
        {id: 'owned', label: 'In Your Bag', short: 'Bag', icon: 'max-potion'},
    ];

    // Categories of both lists. `types` holds the item categories that Python sends.
    const CATEGORIES = [
        {id: 'heal', label: 'Healing', icon: 'potion', types: ['heal']},
        {id: 'pokeball', label: 'Poké Balls', icon: 'poke-ball', types: ['pokeball']},
        {id: 'evolution', label: 'Evolution', icon: 'fire-stone', types: ['evolution']},
        {id: 'ev', label: 'EV training', icon: 'protein', types: ['ev']},
        {id: 'fossil', label: 'Fossils', icon: 'helix-fossil', types: ['fossil']},
        {id: 'other', label: 'Held and other', icon: 'leftovers', types: ['other', 'escape', 'form']},
        {id: 'tm', label: 'TMs', icon: 'Bag_TM_normal_SV_Sprite', types: ['tm']},
    ];

    // What kind of item this is, under its name in the panel.
    const KINDS = {
        tm: 'TM', heal: 'Healing', pokeball: 'Poké Ball', escape: 'Escape',
        evolution: 'Evolution', fossil: 'Fossil', ev: 'EV training', form: 'Form change',
    };

    const USE_LABELS = {
        heal: 'Use on active Pokémon', fossil: 'Revive fossil', escape: 'Escape from battle',
        pokeball: 'Throw at wild Pokémon', evolution: 'Evolve a Pokémon', ev: 'Train active Pokémon',
        form: 'Change a Rotom',
    };

    const ITEM_SPRITES = '../user_files/sprites/items/';
    const POKEMON_SPRITES = '../user_files/sprites/front_default/';

    // Long-time players can have 10,000 or more Pokémon. Search finds the rest.
    const PICKER_LIMIT = 60;

    // Where the goal slider can stop. It shows the next ones after what the player has.
    const GOALS = [1, 2, 3, 4, 5, 10, 15, 20, 25, 30, 40, 50, 75, 99, 150, 200, 300, 500, 999];
    const GOAL_STOPS = 14;
    // A reached goal, in milliseconds: the tick breaks, then the button is an ordinary one
    // again. The rest of the times are in items.css.
    const GOAL_BREAKS = 1100;
    const GOAL_ENDS = 1800;
    // The tick's pixels, each 2px. The same shape is a clip-path in items.css.
    const TICK = ['       ##', '      ###', '##   ### ', '### ###  ', ' #####   ', '  ###    ', '   #     '];

    const state = {
        data: null,
        view: 'in_shop',       // in_shop | owned
        category: 'all',       // all | an id from CATEGORIES
        search: '',
        list: '',              // the view, category and search on screen
        selected: null,        // item name
        last: null,            // the item picked last, where the keyboard goes on
        wish: null,            // the item just put on the wishlist: its tick is stamped once
        draft: null,           // {name, goal} from the slider, until Python has it
        reached: null,         // {name, goal} while the panel shows that a goal is reached
        sale: null,            // {name, count} in the pop-up that asks how many to sell
        busy: false,           // an action is waiting for Python
        tiles: new Map(),      // item name -> its tile, kept so pictures don't flicker
        balls: new Map(),      // item name -> its row in the catch odds
        intro: null,           // the outline of the bars is being explained. null until Python was asked
        picker: {
            item: null,
            taking: false,         // taking the item back instead of giving it
            choices: null,         // null until Python answers
            choicesContext: null,  // the item the choices were made for, or '__base__'
            requestId: 0,
            refreshOnShow: false,
            search: '',
        },
    };

    let bridge = null;

    const $ = (id) => document.getElementById(id);
    const money = (amount) => (amount || 0).toLocaleString() + '¥';
    const holders = (item) => item.equipped_instances || [];
    const openCategory = () => CATEGORIES.find((c) => c.id === state.category);  // undefined for all
    const openPlace = () => openCategory() || VIEWS.find((v) => v.id === state.view);

    function initChannel(callback) {
        if (typeof qt === 'undefined' || !qt.webChannelTransport) {
            console.warn('qt.webChannelTransport unavailable — standalone mode');
            callback(null);
            return;
        }
        new QWebChannel(qt.webChannelTransport, function (channel) {
            bridge = channel.objects.bridge;
            bridge.pokemonChoicesChanged.connect(invalidatePickerChoices);
            window.bridge = bridge;
            window.nav = channel.objects.nav;
            callback(window.nav);
        });
    }

    // Entry from Python
    window.initializeItems = function (data) {
        noticeGoal(state.data, data);
        state.data = data;
        state.busy = false;
        // The Mart and Item Bag menu entries ask for a view, once. A pop-up
        // from the previous view would cover the requested one.
        if (data.initial_view) {
            document.querySelectorAll('dialog[open]').forEach((popUp) => popUp.close());
            state.view = data.initial_view;
        }
        preloadImages((data.items || []).map((item) => item.image_url).filter(Boolean), render);
    };

    // The battle went on while this page was open.
    window.refreshBalls = function (owned, rest) {
        if (!state.data) return;
        const before = state.data;
        state.data = {...before, ...rest};
        for (const item of state.data.items) {
            // A review can give the last item that a goal needs, so those count too.
            if (item.category === 'pokeball' || before.wishlist_goals?.[item.name]) item.owned_quantity = owned[item.name] || 0;
        }
        noticeGoal(before, state.data);
        render();
    };

    function preloadImages(urls, callback) {
        Promise.all(urls.map((url) => new Promise((done) => {
            const image = new Image();
            image.onload = image.onerror = done;
            image.src = url;
        }))).then(callback);
    }

    // ---------- Filters ----------
    function isOwned(item) {
        return item.owned_quantity > 0 || holders(item).length > 0;
    }

    function matches(item, view, category) {
        if (view === 'in_shop' ? !item.in_shop : !isOwned(item)) return false;
        const types = CATEGORIES.find((c) => c.id === category)?.types;
        if (types && !types.includes(item.category)) return false;
        return [item.ui_name, item.name, item.move_type, item.move_type_label, item.category]
            .filter(Boolean).join(' ').toLowerCase().includes(state.search.toLowerCase());
    }

    function openList(view, category) {
        Object.assign(state, {view, category});
        render();
    }

    function setSearch(text) {
        $('shop-search').value = text;
        $('clear-search').classList.toggle('hidden', !text);
        state.search = text.trim();
        render();
    }

    // ---------- Page ----------
    function render() {
        if (!state.data) return;
        const items = state.data.items || [];

        const {cash, reroll_cost: rerollCost} = state.data;
        $('currency-value').textContent = money(cash);
        $('reroll-btn').disabled = cash < rerollCost;
        $('reroll-cost').textContent = cash < rerollCost ? money(rerollCost - cash) + ' short' : money(rerollCost);

        const focused = document.activeElement;  // Moving its row takes the focus away.
        for (const row of document.querySelectorAll('#categories .px-nav')) {
            const {view = state.view, category = 'all'} = row.dataset;
            const isOpen = view === state.view;
            row.setAttribute('aria-current', String(isOpen && category === state.category));
            row.querySelector('.count').textContent = items.filter((item) => matches(item, view, category)).length;
            if (!row.dataset.view) continue;
            row.setAttribute('aria-expanded', String(isOpen));
            if (isOpen && row.nextElementSibling !== $('category-list')) row.after($('category-list'));
        }
        $('category-title').textContent = openPlace().label;
        $('category-select').value = state.view + ' ' + state.category;

        const list = [state.view, state.category, state.search].join();
        const place = shownTiles().indexOf(state.tiles.get(state.last));
        const visible = items.filter((item) => matches(item, state.view, state.category));
        const inShop = state.view === 'in_shop';
        const everyDay = inShop ? state.data.every_day || [] : [];
        const groups = [
            everyDay.map((name) => visible.find((item) => item.name === name)).filter(Boolean),
            visible.filter((item) => !item.is_tm && !everyDay.includes(item.name)),
            visible.filter((item) => item.is_tm),
        ];
        const titled = groups.filter((group) => group.length).length > 1;
        document.querySelectorAll('#items-grid section').forEach((section, index) => {
            section.classList.toggle('hidden', !groups[index].length);
            section.querySelector('.px-heading').classList.toggle('hidden', !titled);
            const list = section.querySelector('.item-tiles');
            const tiles = groups[index].map(paintTile);
            if (tiles.length !== list.childElementCount || tiles.some((tile, i) => tile !== list.children[i])) {
                list.replaceChildren(...tiles);
            }
        });
        document.querySelectorAll('#items-grid .px-heading')[1].textContent = inShop ? 'Only today' : 'Items';
        $('empty-state').classList.toggle('hidden', visible.length > 0);
        $('empty-state').textContent = emptyText();

        const item = visible.find((entry) => entry.name === state.selected);
        const tiles = shownTiles();
        // The arrow keys go on from the last item. If an action took it away, such as a
        // sale, they go on from the one that has its place now.
        if (list === state.list && place >= 0 && !tiles.includes(state.tiles.get(state.last))) {
            state.last = tiles[Math.min(place, tiles.length - 1)]?.dataset.itemName;
        }
        const last = state.tiles.get(item?.name ?? state.last);
        const entry = tiles.includes(last) ? last : tiles[0];
        for (const tile of tiles) {
            tile.setAttribute('aria-current', String(tile.dataset.itemName === item?.name));
            tile.tabIndex = tile === entry ? 0 : -1;  // Tab goes to one tile, then to its actions.
        }
        explain(item);
        uncover(true);
        if (list !== state.list) {
            state.list = list;
            scroller().scrollTop = 0;
            slidByHand = false;
            showSelected();
            document.querySelector('#categories [aria-current="true"]').scrollIntoView({block: 'nearest'});
        }
        keepFocus(focused, item);
        if ($('sell-modal').open) paintSale();
        if ($('confirm-modal').open) paintReroll();
    }

    function showSelected() {
        uncover(true);
        if (currentTile()) showTile(currentTile());
    }

    function emptyText() {
        if (state.search) return `Nothing matches “${state.search}” here.`;
        if (state.view === 'in_shop') return 'Nothing in this category today.';
        return state.category === 'all' ? 'Your bag is empty.' : 'You have nothing in this category.';
    }

    // An action can remove the tile or turn off the button that has the focus.
    // Never move on to another item: a second press would use that one instead.
    function keepFocus(focused, item) {
        if (!focused.matches('.item-tile, #det-actions button, #ball-list button, #reroll-btn, #categories .px-nav')) return;
        if (focused.isConnected && !focused.disabled && focused.getClientRects().length) {
            focused.focus({preventScroll: true});
        } else if (!focusOn(state.tiles.get(item?.name))) {
            focusCategory();
        }
    }

    function element(tag, className = '', text) {
        const node = document.createElement(tag);
        node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    // The sprites of Ankimon's own forms ship with it; same rule as in sprite_functions.py.
    const pokemonSprite = (id, folder = '') =>
        `${id > 20000 ? '../addon_sprites/pokemon/front_default/' : POKEMON_SPRITES}${folder}${id}.png`;

    // Show the first picture that loads. A faint placeholder is the last resort.
    function setSprite(image, ...urls) {
        if (image.dataset.sprite === urls[0]) return;
        image.dataset.sprite = urls[0];
        const sources = [...urls, POKEMON_SPRITES + '0.png'];
        const next = () => {
            image.style.opacity = sources.length > 1 ? '' : '0.25';
            image.src = sources.shift();
        };
        image.onerror = () => sources.length && next();
        next();
    }

    function buildTile() {
        const tile = element('button', 'item-tile px-tile');
        const image = element('img');
        image.alt = '';
        image.decoding = 'sync';
        const facts = element('span', 'tile-facts');
        facts.append(element('span', 'tile-figure'), element('span', 'tile-note'));
        tile.append(image, element('span', 'tile-name'), facts);
        return tile;
    }

    function paintTile(item) {
        let tile = state.tiles.get(item.name);
        if (!tile) {
            tile = buildTile();
            tile.dataset.itemName = item.name;
            state.tiles.set(item.name, tile);
        }
        const [image, name, facts] = tile.children;
        const [figure, note] = facts.children;
        const owned = item.owned_quantity;
        const held = holders(item).length;
        const type = item.move_type_label || item.move_type;
        setSprite(image, item.image_url || '');
        name.textContent = item.ui_name || item.name;
        facts.children[2]?.remove();
        tile.classList.toggle('limited', state.view === 'in_shop' && item.left >= 0);
        if (state.view === 'in_shop') {
            const own = owned ? 'Own ' + owned : '';
            figure.textContent = isSoldOut(item) ? 'Sold out' : money(item.price);
            note.textContent = item.is_tm ? (owned ? 'Owned' : type) : item.left ? item.left + ' left' : own;
            if (item.left && own) facts.append(element('span', 'tile-note', own));
        } else {
            figure.textContent = item.is_tm ? type : owned ? '×' + owned : 'Held ×' + held;
            note.textContent = item.unavailable_label || (owned && held ? 'Held ×' + held : item.in_shop && !isSoldOut(item) ? 'In shop' : '');
        }
        const short = state.view === 'in_shop' && isShort(item);
        tile.classList.toggle('short', short || (state.view === 'in_shop' && isSoldOut(item)));
        tile.title = short ? 'Not enough money' : '';
        return tile;
    }

    // ---------- Panel ----------
    // TMs and items that are never used up can only be bought once.
    function isComplete(item) {
        return item.owned_quantity > 0 && (item.is_tm || isCharm(item) || item.category === 'form');
    }

    function isShort(item) {
        return item.in_shop && !isComplete(item) && !isSoldOut(item) && state.data.cash < item.price;
    }

    // Only what the shop has every day has a limit, and so a `left`.
    function isSoldOut(item) {
        return item.left === 0;
    }

    function isCharm(item) {
        return item.name.toLowerCase() === 'shiny-charm';
    }

    function select(name) {
        if (state.selected === name) return;
        const slid = scroller().scrollLeft;
        state.last = name ?? state.selected;
        state.wish = null;
        state.reached = null;
        saveGoal();
        state.selected = name;
        slidByHand = false;
        render();
        if (!name && slid) glideFrom(-slid);  // Without the panel, all columns fit again.
        document.body.classList.add('tiles-moved');
        showSelected();  // In a narrow window a longer description makes the panel taller.
    }

    function explain(item) {
        const inShop = state.view === 'in_shop';
        $('item-panel').classList.toggle('hidden', !item);
        document.body.classList.toggle('panel-open', !!item);
        if (state.intro && item?.category !== 'pokeball') endIntro();
        if (!item) return;
        setSprite($('det-sprite'), item.image_url || '');
        $('det-name').textContent = item.ui_name || item.name;
        $('det-kind').textContent = kind(item);
        $('det-description').textContent = item.description;
        paintStats(item);
        paintOdds(item);

        const wait = item.category === 'pokeball' ? state.data.throw?.why : '';  // Why no ball can be thrown now
        const owned = item.owned_quantity;
        const {cash} = state.data;
        const complete = isComplete(item);
        const short = isShort(item);
        $('buy-box').classList.toggle('hidden', !item.in_shop);
        const soldOut = isSoldOut(item);
        paintButton($('buy-btn'), complete ? 'Already owned' : soldOut ? 'Sold out' : 'Buy',
            complete || soldOut ? '' : money(item.price), !complete && !soldOut && !short);
        $('det-balance').textContent = complete ? '' : soldOut ? 'The shop has more tomorrow.' : short
            ? `You need ${money(item.price - cash)} more.` : `You will have ${money(cash - item.price)} left.`;
        $('det-balance').classList.toggle('short', short);

        $('use-btn').classList.toggle('hidden', !owned || item.is_tm || isCharm(item));
        paintButton($('use-btn'), item.use_disabled ? item.unavailable_label
            : item.name.toLowerCase() === 'fresh-start-mochi' ? 'Reset EVs'
            : USE_LABELS[item.category] || 'Give to a Pokémon', '×' + owned, !item.use_disabled && !wait);

        $('compatibility-btn').classList.toggle('hidden', !item.is_tm);

        const price = item.sell_price;
        $('sell-btn').classList.toggle('hidden', inShop || !owned);
        paintButton($('sell-btn'), price ? 'Sell' : "Can't be sold", price ? money(price) : '', !!price);

        const held = holders(item);
        $('take-btn').classList.toggle('hidden', !held.length);
        paintButton($('take-btn'), 'Take back', '×' + held.length, true);
        if (held.length === 1) setPokemonName($('take-btn').children[1], held[0].name, held[0].shiny, held[0].gift);

        $('det-note').textContent = !owned ? '' : wait ? wait
            : !inShop && item.is_tm ? 'You keep a TM after using it. Use it in the Pokémon PC.' : '';

        paintWish(item);

        // The main action comes first: buying in the shop, using in the bag.
        const main = inShop ? $('buy-box') : $('use-btn');
        // In the bag Sell is next, so that it is in view under the chances of a ball, too.
        if (main !== $('det-actions').firstElementChild) $('det-actions').prepend(...inShop ? [main] : [main, $('sell-btn')]);
        $('buy-btn').classList.toggle('primary', inShop);
        $('use-btn').classList.toggle('primary', !inShop);
    }

    // Below the other actions: the wish, and how many the player wants. An item that the
    // wishlist cannot hold has no button.
    function paintWish(item) {
        const button = $('wishlist-btn');
        const reached = state.reached?.name === item.name;
        const wished = (state.data.item_wishlist || []).includes(item.name) || reached;
        const goal = reached ? state.reached.goal
            : state.draft?.name === item.name ? state.draft.goal : state.data.wishlist_goals?.[item.name] || 0;
        button.classList.toggle('hidden', !item.wishable);
        button.classList.toggle('reached', reached);
        paintButton(button, reached ? 'Goal reached' : wished ? 'Remove from item wishlist' : 'Add to item wishlist',
            wished && goal ? `${item.owned_quantity}/${goal}` : '', true);
        const tick = button.children[1];
        tick.classList.toggle('wish-tick', wished && !goal);
        tick.classList.toggle('new', wished && !goal && state.wish === item.name);

        const steps = goalSteps(item);
        $('goal-box').classList.toggle('hidden', !wished || !item.takes_goal || !steps.length);
        const slider = $('goal');
        slider.max = steps.length;
        slider.value = reached ? steps.length : goal && steps.filter((step) => step <= goal).length;
        slider.style.setProperty('--level', `${100 * slider.value / steps.length}%`);
        slider.setAttribute('aria-valuetext', goal ? `Until you have ${goal}` : 'None');
        $('goal-value').textContent = goal || 'None';
    }

    function goalSteps(item) {
        return GOALS.filter((step) => step > item.owned_quantity).slice(0, GOAL_STOPS);
    }

    let goalTimer = null;
    function saveGoal() {
        clearTimeout(goalTimer);
        if (!state.draft) return;
        const {name, goal} = state.draft;
        bridge?.setWishlistGoal(name, goal, (result) => {
            if (state.draft?.name === name && state.draft.goal === goal) state.draft = null;
            if (result?.message) showToast(result.message, !result.ok);
            render();
        });
    }

    // Python took the open item off the wishlist because the bag holds its goal.
    let reachedTimer = null;
    function noticeGoal(before, after) {
        const name = state.selected;
        const goal = before?.wishlist_goals?.[name];
        const item = (after.items || []).find((one) => one.name === name);
        if (!goal || !item || after.item_wishlist.includes(name) || item.owned_quantity < goal) return;
        const reached = state.reached = {name, goal};
        const still = () => state.reached === reached;
        clearTimeout(reachedTimer);
        reachedTimer = setTimeout(() => {
            if (!still()) return;
            state.reached = null;
            render();
        }, GOAL_ENDS);
        setTimeout(() => still() && breakTick(), GOAL_BREAKS);
    }

    // The tick comes apart. Each pixel flies off on its own way and falls.
    function breakTick() {
        if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        const from = $('wishlist-btn').children[1].getBoundingClientRect();
        const page = $('det-actions').getBoundingClientRect();
        const left = from.right - 18 - page.left;
        const top = from.top + from.height / 2 - 7 - page.top;
        const colors = ['--accent-blue', '--text-bright', '--hp', '--reward'];
        TICK.forEach((row, y) => [...row].forEach((filled, x) => {
            if (filled === ' ') return;
            const pixel = element('i', 'goal-pixel');
            Object.assign(pixel.style, {left: `${left + 2 * x}px`, top: `${top + 2 * y}px`, background: `var(${colors[(x + 2 * y) % 4]})`});
            const across = (x - 5) * 9 + (Math.random() - 0.5) * 40;
            const up = 34 + Math.random() * 40;
            const snap = (number) => 2 * Math.round(number / 2);
            const frames = Array.from({length: 13}, (_, step) => {
                const time = step / 12;
                return {transform: `translate(${snap(across * time)}px, ${snap(150 * time * time - 2 * up * time)}px) scale(${1 + (x + y) % 2})`,
                    opacity: time < 0.8 ? 1 : 0.5, easing: 'steps(1)'};
            });
            $('det-actions').append(pixel);
            pixel.animate(frames, {duration: 700}).finished.then(() => pixel.remove(), () => pixel.remove());
        }));
    }

    function kind(item) {
        return item.is_tm ? `${item.move_type_label || item.move_type} TM` : KINDS[item.category] || '';
    }

    // A button with its number on the right: a price, a quantity or a holder.
    function paintButton(button, label, figure, enabled) {
        button.children[0].textContent = label;
        button.children[1].textContent = figure;
        button.disabled = !enabled;
    }

    function paintStats(item) {
        const stats = item.is_tm ? [
            ['Class', item.move_damage_class],
            ['Power', item.move_power],
            ['Accuracy', item.move_accuracy],
            ['PP', item.move_pp],
        ].filter(([, value]) => value) : [];
        $('det-stats').replaceChildren(...stats.map(([name, value]) => {
            const row = element('div');
            row.append(element('dt', '', name), element('dd', '', value));
            return row;
        }));
    }

    // ---------- Catch odds ----------
    const BALLS_SHOWN = 5;
    const isMaster = (item) => item.name.toLowerCase() === 'master-ball';

    // The best balls that the player owns, and always the one that is picked. A Master
    // Ball comes last, or it would look like the one to throw at everything.
    function ballsToCompare(picked) {
        const now = (item) => state.data.throw.balls[item.name.toLowerCase()].now;
        const balls = state.data.items
            .filter((item) => item.category === 'pokeball' && (item.owned_quantity > 0 || item === picked))
            .sort((a, b) => isMaster(a) - isMaster(b) || now(b) - now(a));
        const shown = balls.slice(0, BALLS_SHOWN);
        if (!shown.includes(picked)) shown[BALLS_SHOWN - 1] = picked;
        return shown;
    }

    function paintOdds(item) {
        const wild = item.category === 'pokeball' && state.data.throw?.wild;
        $('catch-odds').classList.toggle('hidden', !wild);
        if (!wild) return state.intro && endIntro();
        setSprite($('wild-sprite'), ...(wild.shiny ? ['shiny/', ''] : ['']).map((folder) => pokemonSprite(wild.id, folder)));
        setPokemonName($('wild-name'), wild.name, wild.shiny);
        const rows = ballsToCompare(item).map((ball) => paintBall(ball, ball === item));
        const list = $('ball-list');
        if (rows.length !== list.childElementCount || rows.some((row, i) => row !== list.children[i])) list.replaceChildren(...rows);

        if (state.intro) placeIntro();
        if (state.intro !== null || !widestOutline()) return;
        state.intro = false;
        bridge?.isFirstCatchOdds((isFirst) => {
            state.intro = isFirst && !!widestOutline();
            $('catch-odds').classList.toggle('intro', state.intro);
            $('odds-intro').classList.toggle('hidden', !state.intro);
            if (!state.intro) return;
            widestOutline().bar.scrollIntoView({block: 'nearest'});
            placeIntro();
        });
    }

    // The bar that shows best what an outline is. None if every ball is near its best.
    function widestOutline() {
        const bars = Array.from(ballRows(), (row) => {
            const bar = row.querySelector('.reach');
            const [from, to] = ['--level', '--reach'].map((name) => parseFloat(bar.style.getPropertyValue(name)));
            return {bar, from, to};
        });
        return bars.filter(({from, to}) => to - from > 5).sort((a, b) => (b.to - b.from) - (a.to - a.from))[0];
    }

    // Its arrow points at the middle of the hollow part, from above if there is no room below.
    function placeIntro() {
        const example = widestOutline();
        if (!example) return endIntro();
        const intro = $('odds-intro');
        const box = example.bar.getBoundingClientRect();
        const {offsetWidth: width, offsetHeight: height} = intro;
        const above = box.bottom + height + 10 > innerHeight;
        // From above it goes further right, or it would cover the name over the bar.
        const share = example.from + (example.to - example.from) * (above ? 0.85 : 0.5);
        const point = box.left + box.width * share / 100;
        const left = Math.round(Math.max(8, Math.min(point - width / 2, innerWidth - width - 8)));
        intro.classList.toggle('above', above);
        intro.style.left = left + 'px';
        intro.style.top = Math.round(above ? box.top - height - 8 : box.bottom + 4) + 'px';
        intro.style.setProperty('--arrow', Math.round(point - left) + 'px');
    }

    function endIntro() {
        state.intro = false;
        $('catch-odds').classList.remove('intro');
        $('odds-intro').classList.add('hidden');
    }

    function paintBall(ball, isPicked) {
        let row = state.balls.get(ball.name);
        if (!row) {
            row = element('button', 'px-tile');
            const middle = element('span');
            middle.append(element('span', 'ball-name'), element('span', 'px-meter reach'));
            row.append(element('img'), middle, element('b'));
            row.children[0].alt = '';
            row.addEventListener('click', () => pickBall(ball.name));
            state.balls.set(ball.name, row);
        }
        const {now, most, text} = state.data.throw.balls[ball.name.toLowerCase()];
        const [image, middle, figure] = row.children;
        setSprite(image, ball.image_url);
        middle.children[0].textContent = ball.ui_name;
        const meter = middle.children[1].style;
        meter.setProperty('--level', now + '%');
        meter.setProperty('--reach', most + '%');
        meter.setProperty('--fill', now >= 75 ? 'var(--hp)' : now >= 35 ? 'var(--hp-half)' : 'var(--line-hover)');
        figure.textContent = text;
        row.classList.toggle('chosen', isPicked);
        row.setAttribute('aria-pressed', String(isPicked));
        row.setAttribute('aria-label', `${ball.ui_name}, ${text}, ${Math.round(most)}% at 1 HP`);
        return row;
    }

    // The ball can be hidden by the open list, category or search.
    function pickBall(name) {
        if (!matches(itemNamed(name), state.view, state.category)) {
            setSearch('');
            openList('owned', 'all');
        }
        select(name);
    }

    // ---------- Actions ----------
    // One click, one request: ignore more clicks until Python answers.
    function request(method, ...args) {
        if (!bridge || state.busy) return;
        state.busy = true;
        bridge[method](...args, function (result) {
            if (!result || !result.asking) window.itemUsed(result);
        });
    }

    // Python calls this for an item that asks a question first.
    window.itemUsed = function (result) {
        state.busy = false;
        if (result && result.message) showToast(result.message, !result.ok);
    };

    function itemNamed(name) {
        return (state.data?.items || []).find((item) => item.name === name);
    }

    function onUse() {
        const item = itemNamed(state.selected);
        // These need a Pokémon. The rest act on the active or the wild one.
        if (isPicky(item) || item.category === 'other') openPicker(item);
        else request('useItem', item.name);
    }

    function onTake() {
        const item = itemNamed(state.selected);
        const held = holders(item);
        if (held.length > 1) openPicker(item, true);
        else request('unequipItem', held[0].individual_id, item.name);
    }

    function showToast(message, isError) {
        const toast = $('toast');
        toast.textContent = message;
        toast.classList.toggle('error', isError);
        toast.classList.add('visible');
        clearTimeout(toast._timer);
        toast._timer = setTimeout(() => toast.classList.remove('visible'), 2800);
    }

    // ---------- Who can learn a TM ----------
    const VERDICTS = {can: 'Can Learn', cannot: 'Cannot Learn', knows: 'Already Knows', level: 'Can Relearn'};

    let teamRequest = 0;

    function onCompatibility() {
        const item = itemNamed(state.selected);
        const requestId = ++teamRequest;
        bridge?.getTmTeam(item.name, ({team}) => {
            // The player can click again or go on to something else before Python answers.
            if (requestId !== teamRequest || state.selected !== item.name || document.querySelector('dialog[open]')) return;
            $('team-title').textContent = `Who can learn ${item.ui_name}?`;
            $('team-list').replaceChildren(...(team || []).map(buildMember));
            $('team-note').textContent = !team ? "Your team can't be read right now."
                : !team.length ? 'Your team is empty.'
                : team.some((member) => member.tm === 'level')
                    ? 'Can Relearn: no TM needed. Choose the move under Level-up in the Pokémon PC.' : '';
            $('team-modal').showModal();
        });
    }

    function buildMember(member) {
        const row = element('li');
        const image = element('img');
        const name = element('span', 'member-name');
        image.alt = '';
        setSprite(image, ...[member.sprite, pokemonSprite(member.p)].filter(Boolean));
        setPokemonName(name, member.n, member.s, member.g);
        row.append(image, name, element('span', `px-tag ${member.tm}`, VERDICTS[member.tm]));
        return row;
    }

    // ---------- Sell ----------
    let showCount = null;  // From pixel-slider.js

    function onSell() {
        const item = itemNamed(state.selected);
        state.sale = {name: item.name, count: 1};
        paintSale();
        $('sell-modal').showModal();
        (item.owned_quantity > 1 ? $('sale-slider') : $('sale-ok')).focus();
    }

    // A battle can use some of it up while the pop-up is open.
    function paintSale() {
        const {name, count} = state.sale;
        const {ui_name: title, owned_quantity: owned, sell_price: price} = itemNamed(name) || {};
        if (!owned) return $('sell-modal').close();
        const amount = state.sale.count = Math.min(count, owned);
        $('sale-title').textContent = `Sell ${title}?`;
        $('sale-balance').textContent = money(state.data.cash + amount * price);
        $('sale-count').classList.toggle('hidden', owned < 2);
        showCount(amount, owned);
        $('sale-value').textContent = $('sale-marks').hidden ? `${amount}/${owned}` : '';
        paintButton($('sale-ok'), 'Sell', money(amount * price), true);
    }

    function confirmSale() {
        const {name, count} = state.sale;
        $('sell-modal').close();
        request('sell', name, count);
    }

    // ---------- Reroll ----------
    function onReroll() {
        if (state.data.skip_reroll_confirm) {
            reroll();
            return;
        }
        paintReroll();
        $('confirm-skip').setAttribute('aria-pressed', 'false');
        $('confirm-modal').showModal();
        $('confirm-ok').focus();
    }

    function paintReroll() {
        const {cash, reroll_cost: cost} = state.data;
        $('confirm-cost').textContent = money(cost);
        $('confirm-balance').textContent = money(cash - cost);
    }

    function confirmReroll() {
        if ($('confirm-skip').getAttribute('aria-pressed') === 'true') {
            bridge?.setSkipRerollConfirm(true, function () {});
        }
        $('confirm-modal').close();
        reroll();
    }

    function reroll() {
        openList('in_shop', state.category);  // Show the new stock, also from the bag.
        request('reroll');
    }

    // ---------- Covered column ----------
    // The panel covers the last column, so no tile changes its place or size. The list slides
    // under the edge of its place, as the box does in the Pokémon PC. Where the player has
    // slid it, it stays until they choose another item or list.
    let slidByHand = false;
    let slidTo = 0;     // The first column in sight, for a window that gets wider columns
    let swiped = null;  // The timer that waits for the end of a swipe
    let glides = [];

    const scroller = () => $('items-grid').parentElement;
    const isCovering = () => document.body.classList.contains('panel-open') && !matchMedia('(max-width: 760px)').matches;
    const shownGrids = () => Array.from(document.querySelectorAll('#items-grid section:not(.hidden) .item-tiles'));
    const stopGlide = () => glides.splice(0).forEach((glide) => glide.cancel());

    // `width` is that of a column with its gap. The list has `all`, and `first` is in sight.
    function measureColumns() {
        const style = getComputedStyle(shownGrids()[0] || $('items-grid'));
        const columns = style.gridTemplateColumns.split(' ');
        const width = parseFloat(columns[0]) + parseFloat(style.columnGap) || 1;
        return {width, all: columns.length, first: Math.round(scroller().scrollLeft / width)};
    }

    // It is there at once, and only looks as if it glides: Qt has no smooth scrolling.
    function slideTo(column, gently = false) {
        const list = scroller();
        const before = list.scrollLeft;
        const left = column * measureColumns().width;
        slidTo = column;
        if (Math.abs(left - before) < 1) return;  // Or already on its way there
        stopGlide();
        list.scrollLeft = left;
        if (gently) glideFrom(list.scrollLeft - before);
    }

    // The headings stay where they are.
    function glideFrom(way) {
        if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        glides = shownGrids().map((grid) => grid.animate(
            [{transform: `translateX(${way}px)`}, {transform: 'none'}], {duration: 220, easing: 'ease-out'}));
    }

    // The player takes over from a glide.
    function swipe() {
        stopGlide();
        slidByHand = true;
    }

    // An arrow on the side that has items out of sight
    function paintSlides() {
        const {all, first} = measureColumns();
        const covers = isCovering() && shownGrids().some((grid) => grid.childElementCount >= all);
        $('slide-left').classList.toggle('hidden', !isCovering() || !first);
        $('slide-right').classList.toggle('hidden', !covers || first > 0);
    }

    // The list slides only for a tile that is covered.
    function uncover(gently = false) {
        const tile = currentTile();
        if (tile && isCovering()) {
            const {all, first} = measureColumns();
            const column = Array.from(tile.parentElement.children).indexOf(tile) % all;
            const inSight = column >= first && column < first + all - 1;
            slideTo(slidByHand || inSight ? first : Math.max(0, column + 2 - all), gently);
        } else slidTo = 0;
        paintSlides();
    }

    // Up and down only. scrollIntoView would also move the list sideways, and it goes wrong
    // while the tiles glide.
    function showTile(tile) {
        const [box, place] = [tile.getBoundingClientRect(), scroller().getBoundingClientRect()];
        const above = box.top - 34 - place.top;  // Room for the heading over it
        const below = box.bottom + 8 - place.bottom;
        if (above < 0) scroller().scrollTop += above;
        else if (below > 0) scroller().scrollTop += below;
    }

    function bindSlides() {
        for (const [side, column] of [['left', 0], ['right', 1]]) {
            $(`slide-${side}`).addEventListener('click', () => {
                slideTo(column, true);
                slidByHand = true;
            });
            // The keyboard stays where it is, because the arrow is gone after the click.
            $(`slide-${side}`).addEventListener('mousedown', (e) => e.preventDefault());
        }
        const list = scroller();
        let before = 0;
        list.addEventListener('scroll', () => {
            if (list.scrollLeft === before) return;
            before = list.scrollLeft;
            paintSlides();
            // A swipe can end between two columns.
            clearTimeout(swiped);
            swiped = setTimeout(() => {
                swiped = null;
                slideTo(measureColumns().first, true);
            }, 150);
        }, {passive: true});
        list.addEventListener('touchmove', swipe, {passive: true});
        list.addEventListener('wheel', (e) => Math.abs(e.deltaX) > Math.abs(e.deltaY) && swipe(), {passive: true});
        addEventListener('resize', () => {
            if (!swiped) slideTo(isCovering() ? slidTo : 0);
            uncover();
        });
    }

    // ---------- Pokémon picker ----------
    // Keep the roster in the page until its source changes.
    function invalidatePickerChoices() {
        state.picker.requestId++;
        state.picker.choices = null;
        if ($('picker-modal').open) loadPickerChoices();
    }

    function openPicker(item, taking = false) {
        const picker = state.picker;
        const evolving = item.category === 'evolution' && !taking;
        if (picker.choicesContext !== choicesContext(item)) picker.choices = null;
        Object.assign(picker, {item, taking, search: ''});
        $('picker-title').textContent = item.category === 'form' ? 'Change which Pokémon?'
            : evolving ? 'Evolve which Pokémon?'
            : taking ? 'Take it back from which Pokémon?' : 'Give it to which Pokémon?';
        $('picker-subtitle').textContent = item.ui_name || item.name;
        $('picker-search').value = '';
        // Draw a known roster before the pop-up shows, so that it doesn't flicker.
        if (picker.choices) renderPicker();
        else loadPickerChoices();
        $('picker-modal').showModal();
        $('picker-search').focus();
    }

    // Only some Pokémon can use it.
    function isPicky(item) {
        return item.category === 'evolution' || item.category === 'form';
    }

    function choicesContext(item) {
        return isPicky(item) ? item.name : '__base__';
    }

    function loadPickerChoices() {
        // The window can be closed or on another screen while the picker is
        // still open. Wait until it shows again before reading the collection.
        const {picker} = state;
        picker.refreshOnShow = document.hidden;
        if (picker.refreshOnShow) return;
        renderPicker();
        const {item} = picker;
        const requestId = ++picker.requestId;
        bridge?.getPokemonChoices(item.name, function (result) {
            if (requestId !== picker.requestId) return;
            picker.choices = (result && result.choices) || [];
            picker.choicesContext = choicesContext(item);
            if ($('picker-modal').open) renderPicker();
        });
    }

    // Compact fields from get_pokemon_choices in shop_obj.py: id, p (Pokédex id),
    // b (base species id), n (localized species), nk (nickname), a (search alias),
    // l (level), cp, s (shiny), g (gift), m (active), h (held item), e (can evolve with it).
    function renderPicker() {
        const {taking, choices} = state.picker;
        const item = itemNamed(state.picker.item.name) || state.picker.item;  // Its holders can change.
        const held = new Set(holders(item).map((holder) => holder.individual_id));
        const eligible = (choices || []).filter((choice) => (
            taking ? held.has(choice.id) : !isPicky(item) || choice.e === 1
        ));
        const query = state.picker.search.trim().toLowerCase();
        const found = eligible.filter((choice) => (
            [choice.nk, choice.n, choice.a, choice.h, choice.l, choice.p].filter(Boolean).join(' ').toLowerCase().includes(query)
        ));
        const shown = found.slice(0, PICKER_LIMIT);

        const grid = $('picker-grid');
        grid.replaceChildren(...shown.map(buildPickerTile));
        if (grid.firstChild) grid.firstChild.tabIndex = 0;
        grid.parentElement.scrollTop = 0;
        $('picker-count').textContent = shown.length < found.length
            ? `${shown.length} of ${found.length.toLocaleString()}. Search to narrow it down.` : '';

        // A female Kirlia can't use a Dawn Stone, so the list can be empty before
        // the player searches. Say that instead of blaming the search.
        $('picker-search').classList.toggle('hidden', Boolean(choices) && !eligible.length);
        $('picker-empty').classList.toggle('hidden', found.length > 0);
        $('picker-empty').textContent = !choices ? 'Loading your Pokémon…'
            : !choices.length ? 'You have no Pokémon yet.'
            : !eligible.length && taking ? 'None of your Pokémon hold this item now.'
            : !eligible.length ? 'None of your Pokémon can use this item right now. It stays in your bag.'
            : 'No Pokémon match your search.';
        // The search that had the focus is gone if nobody can use the item.
        if (choices && !eligible.length && $('picker-modal').open) $('picker-close').focus();
    }

    function buildPickerTile(choice) {
        const tile = buildTile();
        const [image, name, facts] = tile.children;
        const [figure, note] = facts.children;
        // Regional and Mega forms without a picture use their base species. A shiny one
        // uses the shiny base species before its own normal colors, as on Team.
        const ids = [choice.p || 0, choice.b].filter((id) => id !== undefined);
        setSprite(image, ...(choice.s ? ['shiny/', ''] : ['']).flatMap((folder) => ids.map((id) => pokemonSprite(id, folder))));
        tile.dataset.id = choice.id;
        tile.tabIndex = -1;
        setPokemonName(name, choice.nk || choice.n || 'Unknown', choice.s, choice.g);
        if (choice.l != null) addFact(figure, 'Lv', choice.l);
        if (choice.cp != null) addFact(figure, 'CP', choice.cp.toLocaleString());
        if (choice.nk) addFact(note, choice.n);
        if (choice.m) addFact(note, 'Active');
        if (choice.h) addFact(note, 'Holds', titleCase(choice.h));
        tile.addEventListener('click', () => onPick(choice));
        return tile;
    }

    // The name of a shiny Pokémon or a gift is in foil. Only screen readers get the words.
    function setPokemonName(label, name, shiny, gift) {
        label.textContent = shiny || gift ? '' : name;
        if (!shiny && !gift) return;
        const foil = element('span', [shiny && 'px-shiny', gift && 'px-gift'].filter(Boolean).join(' '));
        foil.append(element('span', 'sr-only', `${shiny ? 'Shiny ' : ''}${gift ? 'Gift ' : ''}`), name);
        label.append(foil);
    }

    // A quiet label, and its value if it has one.
    function addFact(line, label, value) {
        const fact = element('span', '', label);
        if (value !== undefined) fact.append(' ', element('b', '', value));
        if (line.firstChild) line.append(' ');
        line.append(fact);
    }

    function titleCase(text) {
        return text.replace(/-/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
    }

    function onPick(choice) {
        const {item, taking} = state.picker;
        $('picker-modal').close();
        if (taking) request('unequipItem', choice.id, item.name);
        else request('useItemOnPokemon', item.name, choice.id);
    }

    // ---------- Keyboard ----------
    function focusOn(target) {
        if (!target?.getClientRects().length) return false;
        target.focus({preventScroll: true});
        if ($('items-grid').contains(target)) {
            slidByHand = false;
            uncover(true);
            showTile(target);
        } else target.scrollIntoView({block: 'nearest', inline: 'nearest'});
        return true;
    }

    // The closest element in the direction of an arrow key, as on a D-pad.
    function neighbor(from, elements, key) {
        const vertical = key === 'ArrowUp' || key === 'ArrowDown';
        const sign = key === 'ArrowUp' || key === 'ArrowLeft' ? -1 : 1;
        const [along, across] = vertical ? ['top', 'left'] : ['left', 'top'];
        const start = from.getBoundingClientRect();
        return Array.from(elements, (target) => {
            const box = target.getBoundingClientRect();
            return {target, ahead: (box[along] - start[along]) * sign, aside: Math.abs(box[across] - start[across])};
        }).filter((step) => step.ahead > 5 && (vertical || step.aside < 5))
            .sort((a, b) => a.ahead - b.ahead || a.aside - b.aside)[0]?.target;
    }

    const shownTiles = () => Array.from(document.querySelectorAll('#items-grid .item-tile'));
    const currentTile = () => document.querySelector('#items-grid .item-tile[aria-current="true"]');
    const focusTile = () => focusOn(document.querySelector('#items-grid .item-tile[tabindex="0"]'));
    const focusCategory = () => focusOn(document.querySelector('#categories [aria-current="true"]')) || focusOn($('category-select'));
    const ballRows = () => $('catch-odds').classList.contains('hidden') ? [] : $('ball-list').children;
    const actionButtons = () => Array.from(document.querySelectorAll(
        '#det-actions button:enabled:not(.hidden), #goal-box:not(.hidden) #goal'));
    const focusMainAction = () => focusOn(actionButtons().find((button) => button.matches('.primary')));

    // The lists and categories are on the left, search is above, tiles are in the
    // middle and the selected item's actions are on the right, or below in a narrow
    // window. Returns true if the key did something.
    function onPageKey(key, target) {
        const search = $('shop-search');
        if (key === '/' && target !== search) {
            search.focus();
            search.select();
            return true;
        }
        if (key === 'Escape') {
            if (state.search) {
                setSearch('');
                return focusOn(search);
            }
            if (target.matches('#det-actions *, #ball-list *')) return focusTile();
            if (!currentTile()) return false;  // The window closes.
            target.blur();
            select(null);
            return true;
        }
        if (target === search) return key === 'ArrowDown' && focusTile();
        if (target.matches('.item-tile') && (key === 'Enter' || key === ' ')) {
            select(target.dataset.itemName);
            // Only the main action. When Buy turns off because the money ran out,
            // pressing Enter again must not go on to use or take back the item.
            return focusMainAction();
        }
        if (!key.startsWith('Arrow') || target.matches('select')) return false;

        const vertical = key === 'ArrowUp' || key === 'ArrowDown';
        const step = key === 'ArrowUp' || key === 'ArrowLeft' ? -1 : 1;
        if (target.matches('.px-nav')) {
            if (!vertical) return step > 0 && focusTile();
            const rows = Array.from(document.querySelectorAll('#categories .px-nav'));
            const next = rows[rows.indexOf(target) + step];
            if (!next) return step > 0 && !$('reroll-btn').disabled && focusOn($('reroll-btn'));
            openList(next.dataset.view || state.view, next.dataset.category || 'all');
            return focusOn(next);
        }
        if (target.id === 'reroll-btn') {
            return key === 'ArrowUp' ? focusCategory() : key === 'ArrowRight' && focusTile();
        }
        if (target.matches('.item-tile')) {
            return focusOn(neighbor(target, document.querySelectorAll('#items-grid .item-tile'), key))
                || (step > 0 ? focusMainAction() || focusOn(actionButtons()[0]) || focusOn($('close-panel')) : vertical ? focusOn(search) : focusCategory());
        }
        if ($('item-panel').contains(target)) {
            if (target.id === 'goal' && !vertical) return false;  // Moves the slider.
            return focusOn(neighbor(target, [$('close-panel'), ...ballRows(), ...actionButtons()], key)) || (step < 0 && focusTile())
                || target.id === 'goal';  // Or Down would lower the goal.
        }
        return target === document.body && focusTile();
    }

    function onPopUpKey(popUp, key, target) {
        if (target.id === 'sale-slider') {
            if (key === 'Enter' || key === 'ArrowDown') return focusOn($('sale-ok'));
            return key === 'ArrowUp';  // Or it would raise the number, as Right does.
        }
        if (target.matches('input')) {
            if (key === 'Enter') key = 'ArrowDown';
            if (key !== 'ArrowDown' && key !== 'ArrowUp') return false;
        }
        if (!key.startsWith('Arrow')) return false;
        // Go through the tiles first. The rest can be closer when they scroll.
        const stops = Array.from(popUp.querySelectorAll('button, input')).filter((stop) => stop.getClientRects().length);
        const tiles = stops.filter((stop) => stop.matches('.item-tile'));
        return (target.matches('.item-tile') && focusOn(neighbor(target, tiles, key)))
            || focusOn(neighbor(target, stops, key));
    }

    function onKeyDown(event) {
        const {key} = event;
        const target = document.activeElement;
        if (event.defaultPrevented || event.isComposing || event.metaKey || event.ctrlKey || event.altKey) return;
        if (state.intro && !event.repeat) {
            endIntro();
            // It covers the buttons, so these keys only close it.
            if (key === 'Enter' || key === ' ' || key === 'Escape') {
                event.preventDefault();
                return;
            }
        }
        // Holding Enter must not buy, use or reroll again and again.
        if (event.repeat && (key === 'Enter' || key === ' ') && target.matches('button')) {
            event.preventDefault();
            return;
        }
        const popUp = document.querySelector('dialog[open]');
        if (popUp) {
            // An Escape that the page leaves alone also closes the window.
            if (key === 'Escape') popUp.close();
            else if (!onPopUpKey(popUp, key, target)) return;
            event.preventDefault();
        } else if ($('nav-menu').classList.contains('hidden') && onPageKey(key, target)) {
            event.preventDefault();
        }
    }

    // ---------- Wiring ----------
    function navRow(className, {label, icon}, open) {
        const row = element('button', 'px-nav ' + className);
        const image = element('img', 'icon-item-sprite');
        image.alt = '';
        image.src = ITEM_SPRITES + icon + '.png';
        row.append(image, label, element('span', 'count'));
        // Opening a list moves the rows, so the second click of a double click
        // would land on another one.
        row.addEventListener('click', (e) => e.detail < 2 && open());
        return row;
    }

    function buildSidebar() {
        const select = $('category-select');
        for (const view of VIEWS) {
            const row = navRow('view', view, () => {
                // The other list opens at the same category. The open list leads
                // back to everything in it, which its arrow shows.
                openList(view.id, view.id === state.view ? 'all' : state.category);
            });
            row.dataset.view = view.id;
            row.prepend(element('span', 'px-arrow previous'));
            $('categories').append(row);

            // A narrow window has one menu for both lists in place of the sidebar.
            const group = element('optgroup');
            group.label = view.label;
            group.append(new Option(view.label, view.id + ' all'),
                ...CATEGORIES.map(({id, label}) => new Option(`${view.short}: ${label}`, view.id + ' ' + id)));
            select.append(group);
        }
        const list = element('div');
        list.id = 'category-list';
        for (const category of CATEGORIES) {
            const row = navRow('', category, () => openList(state.view, category.id));
            row.dataset.category = category.id;
            list.append(row);
        }
        $('categories').append(list);
        select.addEventListener('change', () => openList(...select.value.split(' ')));
    }

    function bindUI() {
        // Picking an item opens the panel and can slide the list, so the second half of a
        // double click could land on Buy or on another item. It only counts where the
        // first half was. The keyboard has no `detail`.
        let started = null;
        for (const type of ['mousedown', 'click']) {
            document.addEventListener(type, (e) => {
                const button = e.target.closest('button');
                if (e.detail < 2) {
                    if (type === 'mousedown') started = button;
                } else if (button !== started) {
                    e.preventDefault();
                    e.stopPropagation();
                }
            }, true);
        }

        $('shop-search').addEventListener('input', (e) => setSearch(e.target.value));
        $('clear-search').addEventListener('click', () => {
            setSearch('');
            $('shop-search').focus();
        });

        for (const type of ['focusin', 'click']) {
            $('items-grid').addEventListener(type, (e) => {
                const tile = e.target.closest('.item-tile');
                if (tile) select(tile.dataset.itemName);
            });
        }
        $('close-panel').addEventListener('click', () => {
            $('close-panel').blur();
            select(null);
        });
        document.addEventListener('pointermove', () => document.body.classList.remove('tiles-moved'));
        // A press on the intro itself doesn't reach the button under it. The second half
        // of the double click that picked the ball doesn't count.
        document.addEventListener('mousedown', (e) => state.intro && e.detail < 2 && endIntro(), true);
        for (const type of ['resize', 'scroll']) window.addEventListener(type, () => state.intro && placeIntro(), true);
        $('buy-btn').addEventListener('click', () => {
            const item = itemNamed(state.selected);
            saveGoal();  // The last one goes first, so that this purchase counts.
            request('buy', item.name, item.is_tm);
        });
        $('use-btn').addEventListener('click', onUse);
        $('compatibility-btn').addEventListener('click', onCompatibility);
        $('team-close').addEventListener('click', () => $('team-modal').close());
        $('sell-btn').addEventListener('click', onSell);
        showCount = window.pixelSlider($('sale-count'), (count) => {
            state.sale.count = count;
            paintSale();
        });
        $('sale-cancel').addEventListener('click', () => $('sell-modal').close());
        $('sale-ok').addEventListener('click', confirmSale);
        bindSlides();
        $('take-btn').addEventListener('click', onTake);
        $('wishlist-btn').addEventListener('click', () => {
            const item = itemNamed(state.selected);
            if (!item || state.reached) return;
            saveGoal();
            state.wish = (state.data.item_wishlist || []).includes(item.name) ? null : item.name;
            request('toggleWishlist', item.name);
        });
        $('goal').addEventListener('input', () => {
            const item = itemNamed(state.selected);
            if (state.reached) return paintWish(item);  // It is off the wishlist already.
            state.draft = {name: item.name, goal: [0, ...goalSteps(item)][$('goal').value]};
            paintWish(item);
            clearTimeout(goalTimer);
            goalTimer = setTimeout(saveGoal, 250);
        });

        $('reroll-btn').addEventListener('click', onReroll);
        $('confirm-skip').addEventListener('click', (e) => {
            const skip = e.currentTarget;
            skip.setAttribute('aria-pressed', String(skip.getAttribute('aria-pressed') !== 'true'));
        });
        $('confirm-cancel').addEventListener('click', () => $('confirm-modal').close());
        $('confirm-ok').addEventListener('click', confirmReroll);
        $('picker-close').addEventListener('click', () => $('picker-modal').close());
        for (const popUp of document.querySelectorAll('dialog')) {
            // A click on the shade around the box closes it. Selecting text and
            // letting go of the mouse out there does not.
            let pressed = null;
            popUp.addEventListener('pointerdown', (e) => { pressed = e.target; });
            popUp.addEventListener('click', (e) => {
                if (e.target === popUp && pressed === popUp) popUp.close();
            });
        }

        // Typing fast in a list of 16,000 must not redraw it for every letter.
        let searchTimer = null;
        $('picker-search').addEventListener('input', (e) => {
            state.picker.search = e.target.value;
            clearTimeout(searchTimer);
            searchTimer = setTimeout(renderPicker, 80);
        });
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden && $('picker-modal').open && state.picker.refreshOnShow) loadPickerChoices();
        });
        document.addEventListener('keydown', onKeyDown);
    }

    document.addEventListener('DOMContentLoaded', () => {
        buildSidebar();
        bindUI();
        // The page has one channel, so it hands its NavBridge to the shared
        // screen menu. See nav-switcher.js.
        initChannel((nav) => {
            if (window.wireNavSwitcher) window.wireNavSwitcher(nav);
        });
    });
})();
