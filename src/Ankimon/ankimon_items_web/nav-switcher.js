// The menu behind the title in the top left of every web shell screen.
//
// A page only holds the trigger. The menu is built here, so that every screen
// lists the same places:
//
//     <div id="nav-switcher" class="nav-switcher pixel-ui" data-screen="items">
//         <button id="nav-trigger" class="nav-trigger px-notch" ...>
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
        {id: 'items', name: 'Items', icon: 'max-potion', about: "Your inventory and today's Mart"},
        {id: 'ankidex', name: 'Ankidex', icon: 'poke-ball', about: 'Browse caught Pokémon'},
        {id: 'team', name: 'Team', icon: 'great-ball', about: 'Your active 6 Pokémon'},
        {id: 'profile', name: 'Profile', icon: 'water-gem', about: 'Card, badges & avatar'},
        {id: 'settings', name: 'Settings', icon: 'x-speed', about: 'Configure Ankimon'},
        {id: 'mobile', name: 'Mobile & Web Reviews', icon: 'elixir', about: 'Battles from your other devices'},
        {id: 'update_manager', name: 'Update Manager', icon: 'up-grade', about: 'Check and install Ankimon updates'},
        {id: 'backup_manager', name: 'Backup Manager', icon: 'skull-fossil', about: 'Create and restore backups'},
    ];
    const SPRITES = new URL('../user_files/sprites/items/', document.currentScript.src).href;
    const ALERT = '<span class="px-alert" role="img" aria-label="Battles are waiting" hidden></span>';

    const switcher = document.getElementById('nav-switcher');
    const trigger = document.getElementById('nav-trigger');
    if (!switcher || !trigger) return;
    const here = switcher.dataset.screen;
    // Battle History is a page of Mobile & Web Reviews, not a place in the menu.
    const section = here === 'history' ? 'mobile' : here;

    trigger.insertAdjacentHTML('beforeend', ALERT + '<span class="nav-chevron" aria-hidden="true"></span>');
    trigger.insertAdjacentHTML('afterend', `
        <div id="nav-menu" class="nav-menu px-box hidden">
            <div class="nav-menu-list" role="menu" aria-label="Ankimon screens">
                ${SCREENS.map(screen => `
                <button type="button" class="nav-menu-item px-nav" role="menuitem" tabindex="-1" data-screen="${screen.id}"${screen.id === section ? ' aria-current="true"' : ''}>
                    <img src="${SPRITES}${screen.icon}.png" class="icon-item-sprite" alt="">
                    <span>${screen.name}</span>${screen.id === 'mobile' ? ALERT : ''}
                </button>`).join('')}
            </div>
            <p id="nav-menu-help" role="status"></p>
        </div>`);
    const menu = document.getElementById('nav-menu');
    const help = document.getElementById('nav-menu-help');
    const items = Array.from(menu.querySelectorAll('.nav-menu-item'));
    let waiting = 0;

    const isOpen = () => !menu.classList.contains('hidden');

    function explain(item) {
        const screen = SCREENS[items.indexOf(item)];
        help.textContent = screen.id === 'mobile' && waiting
            ? `${waiting} ${waiting === 1 ? 'battle is' : 'battles are'} waiting for you`
            : screen.about;
    }

    // One cursor for the mouse and the keyboard: it is always on the focused row.
    function moveTo(item) {
        items.forEach(other => other.classList.toggle('current', other === item));
        explain(item);
        item.focus({preventScroll: true});
    }

    function open() {
        menu.classList.remove('hidden');
        trigger.setAttribute('aria-expanded', 'true');
        const item = items.find(other => other.dataset.screen === section) || items[0];
        moveTo(item);
        item.scrollIntoView({block: 'nearest'});
    }

    function close() {
        // A click on another control keeps the focus it just took.
        const lost = document.activeElement === document.body || menu.contains(document.activeElement);
        menu.classList.add('hidden');
        trigger.setAttribute('aria-expanded', 'false');
        if (lost) trigger.focus({preventScroll: true});
    }

    function onKeyDown(event) {
        if (!isOpen()) {
            if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
            open();
        } else {
            const index = items.indexOf(document.activeElement);
            const next = {ArrowDown: index + 1, ArrowUp: index - 1, Home: 0, End: -1}[event.key];
            if (next !== undefined) {
                const item = items[(next + items.length) % items.length];
                moveTo(item);
                item.scrollIntoView({block: 'nearest'});
            } else if (event.key === 'Escape' || event.key === 'Tab') {
                close();
            }
        }
        // The page's own shortcuts wait until the menu closes. Tab, Enter and
        // Space still do what the browser does with them.
        event.stopPropagation();
        if (!['Tab', 'Enter', ' '].includes(event.key)) event.preventDefault();
    }

    window.updateNavSwitcherUnresolvedCount = function (count) {
        waiting = Math.max(0, Number(count) || 0);
        switcher.querySelectorAll('.px-alert').forEach(mark => { mark.hidden = !waiting; });
        const current = items.find(item => item.classList.contains('current'));
        if (isOpen() && current) explain(current);
    };

    // Wire the menu to a NavBridge. Safe to call with a falsy nav (standalone /
    // no bridge) — nav-switcher.css then shows the title alone.
    window.wireNavSwitcher = function (nav) {
        if (!nav) return;
        document.body.classList.add('shell-mode');

        trigger.addEventListener('click', () => (isOpen() ? close() : open()));
        switcher.addEventListener('keydown', onKeyDown);
        document.addEventListener('click', event => {
            if (isOpen() && !switcher.contains(event.target)) close();
        }, true);
        // The shell keeps each page alive, so don't leave the menu open on it.
        document.addEventListener('visibilitychange', () => {
            if (document.hidden && isOpen()) close();
        });

        // Keep the focus on the row when the player clicks beside it.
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
                    // The shell keeps this page. On the way back, the arrow
                    // keys should work the page and not open this menu.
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
    };

    // For pages that have NO QWebChannel of their own (e.g. Ankidex): build the
    // single channel here and wire from it. Pages that create their own channel
    // must NOT call this — they call wireNavSwitcher(nav) from their callback.
    window.initNavSwitcher = function () {
        if (typeof qt === 'undefined' || !qt.webChannelTransport) return;
        new QWebChannel(qt.webChannelTransport, function (channel) {
            window.wireNavSwitcher(channel.objects && channel.objects.nav);
        });
    };
})();
