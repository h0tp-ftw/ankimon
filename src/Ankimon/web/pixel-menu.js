// Pixel UI dropdowns. The system draws the menu of a <select> itself and ignores
// the page's styles, so this opens the choices in a px-menu instead.
//
// Load this file on a pixel UI page that has a dropdown. There is nothing to set
// up, and it also works for dropdowns that are added later. The <select> stays in
// charge: it keeps the label and the value, and fires its usual input and change
// events. A stepper has no menu and is left alone. Group labels are not shown. With
// `data-dpad`, the arrow keys go on to the next control, so only Enter and Space open it.
(function () {
    'use strict';

    let menu = null;       // The open menu
    let select = null;     // The dropdown it belongs to
    let typed = '';        // Letters typed to find a choice
    let typedTimer = null;
    let swallowClick = false;
    let held = null;       // Where the mouse took the scroll bar: {y, top}

    const dropdownAt = target => target.closest?.('.pixel-ui select:not(.px-stepper select, [multiple], :disabled)');
    const choices = () => Array.from(menu.querySelectorAll('[role="option"]:not([aria-disabled="true"])'));

    function open(dropdown) {
        close();
        select = dropdown;
        menu = document.createElement('div');
        menu.className = 'px-box px-menu over';
        menu.setAttribute('role', 'listbox');
        menu.setAttribute('aria-label', select.getAttribute('aria-label') || select.labels?.[0]?.textContent.trim() || '');
        for (const option of select.options) {
            if (option.closest('[hidden]')) continue;
            const choice = document.createElement('button');
            choice.type = 'button';
            choice.setAttribute('role', 'option');
            choice.setAttribute('aria-selected', String(option.selected));
            if (option.matches(':disabled')) choice.setAttribute('aria-disabled', 'true');
            choice.tabIndex = -1;
            choice.textContent = option.text;
            choice.option = option;
            menu.append(choice);
        }
        select.setAttribute('aria-expanded', 'true');
        // Inside a pop-up, so that it stays in the pop-up's focus and reading order.
        (select.closest('[role="dialog"]') || document.body).append(menu);
        place();
        focus(menu.querySelector('[aria-selected="true"]:not([aria-disabled="true"])') || choices()[0], 'center');
    }

    // Under the dropdown, or above it when there is more room.
    function place() {
        const gap = 4;
        const field = select.getBoundingClientRect();
        const below = innerHeight - field.bottom - 2 * gap;
        const above = field.top - 2 * gap;
        menu.style.minWidth = `${field.width}px`;
        const upward = menu.offsetHeight > below && above > below;
        menu.style.maxHeight = `${upward ? above : below}px`;
        menu.style.top = `${upward ? field.top - gap - menu.offsetHeight : field.bottom + gap}px`;
        addBar();
        menu.style.left = `${Math.max(gap, Math.min(field.left, innerWidth - menu.offsetWidth - gap))}px`;
    }

    // A long menu has a scroll bar in pixels. It is no control for the keyboard.
    function addBar() {
        if (menu.scrollHeight <= menu.clientHeight + 1) return;
        const bar = document.createElement('div');
        bar.className = 'bar';
        bar.setAttribute('aria-hidden', 'true');
        const thumb = document.createElement('i');
        thumb.className = 'px-notch';
        bar.append(thumb);
        menu.prepend(bar);
        const list = menu;
        const move = () => {
            const share = list.clientHeight / list.scrollHeight;
            bar.style.setProperty('--from', `${Math.round(list.scrollTop * share)}px`);
            bar.style.setProperty('--length', `${Math.round(list.clientHeight * share)}px`);
        };
        list.addEventListener('scroll', move);
        move();
    }

    function focus(choice, block = 'nearest') {
        if (!choice) return;
        choice.focus({preventScroll: true});
        choice.scrollIntoView({block});
    }

    function close(refocus = false) {
        if (!menu) return;
        const [closing, dropdown] = [menu, select];
        menu = select = null;  // Removing the menu moves the focus, which must not close it again.
        typed = '';
        closing.remove();
        dropdown.removeAttribute('aria-expanded');
        if (refocus) dropdown.focus({preventScroll: true});
    }

    // An unfocused WebEngine page can hide a dialog without a focusout.
    window.closePixelMenuIn = container => {
        if (menu && container.contains(menu)) close();
    };

    function choose(choice) {
        if (!choice || choice.getAttribute('aria-disabled') === 'true') return;
        const dropdown = select;
        const {option} = choice;
        close(true);
        // The page can have replaced the dropdown or its options while the menu was open.
        const current = dropdown.contains(option) ? option : Array.from(dropdown.options).find(other => other.value === option.value);
        if (!dropdown.isConnected || !current || current.selected || current.matches(':disabled')) return;
        current.selected = true;
        for (const type of ['input', 'change']) dropdown.dispatchEvent(new Event(type, {bubbles: true}));
    }

    function find(letter) {
        clearTimeout(typedTimer);
        typedTimer = setTimeout(() => { typed = ''; }, 700);
        // The same letter again goes to the next match.
        const again = typed === letter;
        typed = again ? letter : typed + letter;
        const list = choices();
        const from = list.indexOf(document.activeElement) + (again || typed.length === 1 ? 1 : 0);
        focus([...list.slice(from), ...list.slice(0, from)].find(choice => choice.textContent.trim().toLowerCase().startsWith(typed)));
    }

    // These run before the page's own handlers, so that a key meant for the menu
    // does not also move the page's cursor or close the pop-up behind it.
    addEventListener('keydown', event => {
        if (event.isComposing) return;
        if (event.metaKey || event.ctrlKey) {
            if (event.key.length === 1) close(true);  // A shortcut such as Ctrl+S is for the page.
            return;
        }
        if (!menu) {
            const dropdown = dropdownAt(event.target);
            const keys = ['Enter', ' ', 'F4'];
            if (!dropdown?.matches('[data-dpad]')) keys.push('ArrowDown', 'ArrowUp');
            if (!dropdown || !keys.includes(event.key)) return;
            open(dropdown);
        } else {
            const list = choices();
            const index = list.indexOf(document.activeElement);
            const last = list.length - 1;
            const moves = {ArrowDown: index + 1, ArrowUp: index - 1, PageDown: index + 8, PageUp: index - 8, Home: 0, End: last};
            if (event.key in moves) focus(list[Math.max(0, Math.min(last, moves[event.key]))]);
            else if (event.key === 'Escape' || event.key === 'F4') close(true);
            else if (event.key === 'Enter' || (event.key === ' ' && !typed)) choose(document.activeElement);
            else if (event.key === 'Tab') {
                close(true);  // And let Tab go on from the dropdown.
                return;
            } else if (event.key.length === 1) find(event.key.toLowerCase());
        }
        event.preventDefault();
        event.stopImmediatePropagation();
    }, true);

    addEventListener('mousedown', event => {
        swallowClick = false;
        if (menu?.contains(event.target)) {
            event.preventDefault();
            const bar = event.target.closest('.bar');
            if (bar) {
                held = {y: event.clientY, top: menu.scrollTop};
                bar.classList.add('held');
            }
            return;
        }
        const dropdown = dropdownAt(event.target);
        const wasOpen = select;
        if (dropdown && !event.button) {
            event.preventDefault();  // Keeps the system's menu away.
            if (wasOpen === dropdown) close(true);
            else open(dropdown);
        } else if (wasOpen) {
            // A click elsewhere only closes the menu, like the system's own.
            event.preventDefault();
            close(true);
            swallowClick = !event.button;
        }
    }, true);
    addEventListener('mousemove', event => {
        if (held && menu) menu.scrollTop = held.top + (event.clientY - held.y) * (menu.scrollHeight / menu.clientHeight);
    });
    addEventListener('mouseup', event => {
        if (held) {
            held = null;
            menu?.querySelector('.bar')?.classList.remove('held');
            // The click that follows is not for the page, wherever the mouse is by now.
            swallowClick = true;
            setTimeout(() => { swallowClick = false; });
            return;
        }
        if (!event.button && menu?.contains(event.target)) choose(event.target.closest('[role="option"]'));
        setTimeout(() => { swallowClick = false; });
    }, true);
    addEventListener('click', event => {
        if (menu?.contains(event.target)) choose(event.target.closest('[role="option"]'));
        else if (!swallowClick) return;
        swallowClick = false;
        event.preventDefault();
        event.stopImmediatePropagation();
    }, true);
    addEventListener('mousemove', event => {
        const choice = menu?.contains(event.target) && event.target.closest('[role="option"]:not([aria-disabled="true"])');
        if (choice && choice !== document.activeElement) choice.focus({preventScroll: true});
    }, true);

    addEventListener('focusout', event => {
        // Without a next element, the player went to another window.
        if (menu?.contains(event.target) && !menu.contains(event.relatedTarget)) close(!event.relatedTarget);
    });
    addEventListener('scroll', event => {
        if (menu && event.target.contains(select)) close(true);  // The dropdown moved away.
    }, true);
    addEventListener('resize', () => close(true));
})();
