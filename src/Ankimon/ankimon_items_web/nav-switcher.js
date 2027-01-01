// The menu behind the title in the top left of every web shell screen.
//
// A page only holds the trigger. The menu is built here, so that every screen
// lists the same places:
//
//     <div id="nav-switcher" class="nav-switcher pixel-ui" data-screen="items">
//         <button id="nav-trigger" class="nav-trigger px-name" ...>
//
// IMPORTANT: this never creates its own QWebChannel when wireNavSwitcher() is
// used. A page that already builds a channel must pass its `nav` to
// wireNavSwitcher(nav) — creating a SECOND channel over the same transport
// overwrites the first's `transport.onmessage`, so one of them never finishes
// initializing. Pages with NO channel of their own (Ankidex) call
// initNavSwitcher(), which builds the single channel and wires from it.

(function () {
    'use strict';

    // In menu order. NavBridge in shop_obj.py has an open<Screen>() for each id.
    const SCREENS = [
        {id: 'items', name: 'Items', icon: 'max-potion'},
        {id: 'ankidex', name: 'Ankidex', icon: 'poke-ball'},
        {id: 'team', name: 'Team', icon: 'great-ball'},
        {id: 'pc', name: 'Pokémon PC', icon: 'ultra-ball'},
        {id: 'profile', name: 'Profile', icon: 'water-gem'},
        {id: 'friends', name: 'Friends', icon: 'campfire', bundled: true},
        {id: 'settings', name: 'Settings', icon: 'x-speed'},
        {id: 'mobile', name: 'Mobile & Web Reviews', icon: 'elixir'},
        {id: 'update_manager', name: 'Update Manager', icon: 'up-grade'},
        {id: 'backup_manager', name: 'Backup Manager', icon: 'dubious-disc'},
    ];
    const SPRITES = new URL('../user_files/sprites/items/', document.currentScript.src).href;
    const BUNDLED_SPRITES = new URL('../addon_sprites/items/', document.currentScript.src).href;
    const ALERT = '<span class="px-alert" role="img" hidden></span>';

    const switcher = document.getElementById('nav-switcher');
    const trigger = document.getElementById('nav-trigger');
    if (!switcher || !trigger) return;
    const here = switcher.dataset.screen;
    // Battle History is a page of Mobile & Web Reviews, not a place in the menu.
    const section = here === 'history' ? 'mobile' : here;

    trigger.insertAdjacentHTML('beforeend', ALERT + '<span class="nav-chevron" aria-hidden="true"></span>');
    trigger.insertAdjacentHTML('afterend', `
        <div id="nav-menu" class="nav-menu px-places hidden" role="menu" aria-label="Ankimon screens">
            ${SCREENS.map(screen => `
            <button type="button" class="nav-menu-item px-nav" role="menuitem" tabindex="-1" data-screen="${screen.id}"${screen.id === section ? ' aria-current="true"' : ''}>
                <img src="${screen.bundled ? BUNDLED_SPRITES : SPRITES}${screen.icon}.png" class="icon-item-sprite" alt="">
                <span>${screen.name}</span>${['mobile', 'update_manager'].includes(screen.id) ? ALERT : ''}
            </button>`).join('')}
        </div>`);
    const menu = document.getElementById('nav-menu');
    const items = Array.from(menu.querySelectorAll('.nav-menu-item'));

    const isOpen = () => !menu.classList.contains('hidden');

    // One cursor for the mouse and the keyboard: it is always on the focused place.
    function moveTo(item) {
        items.forEach(other => other.classList.toggle('current', other === item));
        item.focus({preventScroll: true});
    }

    function open() {
        menu.classList.remove('hidden');
        trigger.setAttribute('aria-expanded', 'true');
        moveTo(items.find(item => item.dataset.screen === section) || items[0]);
    }

    function close() {
        // A click on another control keeps the focus it just took.
        const lost = document.activeElement === document.body || menu.contains(document.activeElement);
        menu.classList.add('hidden');
        trigger.setAttribute('aria-expanded', 'false');
        if (lost) trigger.focus({preventScroll: true});
    }

    function onKeyDown(event) {
        // Only a click opens the menu, or Enter and Space, which click the title. The
        // title keeps the focus after closing, so the arrow keys belong to the page.
        if (!isOpen()) return;
        const index = items.indexOf(document.activeElement);
        // Left and right visit every place, up and down stay in the column.
        const columns = items.filter(item => item.offsetTop === items[0].offsetTop).length;
        const column = items.map((_, i) => i).filter(i => i % columns === index % columns);
        const row = column.indexOf(index);
        const next = {
            ArrowRight: index + 1, ArrowLeft: index - 1,
            ArrowDown: column[(row + 1) % column.length], ArrowUp: column[(row - 1 + column.length) % column.length],
            Home: 0, End: -1,
        }[event.key];
        if (next !== undefined) {
            moveTo(items[(next + items.length) % items.length]);
        } else if (event.key === 'Escape' || event.key === 'Tab') {
            close();
        }
        // The page's own shortcuts wait until the menu closes. Tab, Enter and
        // Space still do what the browser does with them.
        event.stopPropagation();
        if (!['Tab', 'Enter', ' '].includes(event.key)) event.preventDefault();
    }

    // What waits on a screen, in words. The title shows the sparkle for all of them.
    const waiting = {};
    function setWaiting(place, label) {
        waiting[place] = label;
        switcher.querySelectorAll('.px-alert').forEach(mark => {
            const item = mark.closest('.nav-menu-item');
            const text = item ? waiting[item.dataset.screen] : Object.values(waiting).filter(Boolean).join('. ');
            mark.hidden = !text;
            mark.setAttribute('aria-label', text || '');
        });
    }

    window.updateNavSwitcherUnresolvedCount = function (count) {
        setWaiting('mobile', count > 0 ? (count === 1 ? '1 battle is waiting' : `${count} battles are waiting`) : '');
    };
    window.updateNavSwitcherUpdates = label => setWaiting('update_manager', label);

    // Wire the menu to a NavBridge. Safe to call with a falsy nav (standalone /
    // no bridge) — nav-switcher.css then shows the title alone.
    window.wireNavSwitcher = function (nav) {
        if (!nav) return;
        document.body.classList.add('shell-mode');

        trigger.addEventListener('click', () => (isOpen() ? close() : open()));
        switcher.addEventListener('keydown', onKeyDown);
        document.addEventListener('click', event => {
            // The dimmed page belongs to the menu element, around its places.
            if (isOpen() && (event.target === menu || !switcher.contains(event.target))) close();
        }, true);
        // The shell keeps each page alive, so don't leave the menu open on it.
        document.addEventListener('visibilitychange', () => {
            if (document.hidden && isOpen()) close();
        });

        // Keep the focus on the place when the player clicks beside it.
        menu.addEventListener('mousedown', event => event.preventDefault());
        items.forEach(item => {
            item.addEventListener('pointermove', event => {
                if (event.pointerType === 'mouse' && !item.classList.contains('current')) moveTo(item);
            });
            item.addEventListener('click', () => {
                const {screen} = item.dataset;
                close();
                if (screen === here) return;
                const slot = 'open' + screen.replace(/(?:^|_)(\w)/g, (_, letter) => letter.toUpperCase());
                const navigate = () => {
                    // The shell keeps this page. On the way back, Enter should
                    // work the page and not open this menu.
                    trigger.blur();
                    if (typeof nav[slot] === 'function') nav[slot]();
                };
                // Give the active page a chance to intercept (e.g. Settings
                // guarding unsaved edits). A guard returns true when it takes
                // ownership of navigation and will call `navigate` itself.
                const guard = window.navBeforeLeave;
                if (typeof guard === 'function' && guard(navigate) === true) return;
                navigate();
            });
        });

        if (typeof nav.getPendingReviewsCount === 'function') {
            nav.getPendingReviewsCount(window.updateNavSwitcherUnresolvedCount);
        }
        if (typeof nav.getWaitingUpdates === 'function') {
            nav.getWaitingUpdates(window.updateNavSwitcherUpdates);
        }
    };

    // For pages that have NO QWebChannel of their own (e.g. Ankidex): build the
    // single channel here and wire from it. Pages that create their own channel
    // must NOT call this — they call wireNavSwitcher(nav) from their callback.
    // `onReady` gets the page's own bridges.
    window.initNavSwitcher = function (onReady) {
        if (typeof qt === 'undefined' || !qt.webChannelTransport) return;
        new QWebChannel(qt.webChannelTransport, function (channel) {
            window.wireNavSwitcher(channel.objects && channel.objects.nav);
            if (onReady) onReady(channel.objects || {});
        });
    };
})();
