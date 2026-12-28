// The pop-up on Profile that opens a gift code. gift_bridge.py asks the server and saves
// the Pokémon. Its answer comes to showGift. A show from gift_shows plays around it.

(function () {
    'use strict';

    const $ = id => document.getElementById(id);
    const popUp = $('gift-dialog');
    const picture = $('gift-picture');
    const boxes = Array.from({length: 12}, (_, i) => {
        const box = document.createElement('input');
        box.className = 'px-field';
        box.autocomplete = 'off';
        box.spellcheck = false;
        box.setAttribute('aria-label', `Character ${i + 1} of 12`);
        if (i === 4 || i === 8) $('gift-code').append(document.createElement('i'));
        $('gift-code').append(box);
        return box;
    });
    const show = window.GiftShow;
    // The buttons that show now
    const buttons = () => Array.from(popUp.querySelectorAll(`${popUp.dataset.step === 'open' ? '#gift-opened' : '#gift-form'} button:not([hidden])`));
    // profile.js connects it once the page has its channel.
    const bridge = new Promise(resolve => { window.connectGift = resolve; });
    show.getFile = async path => (await bridge).picture(path);

    // "closed" is a present with the form under it, "busy" waits for the server.
    function setStep(step, status, choose) {
        popUp.dataset.step = step;
        say(status, choose);
        for (const box of boxes) box.readOnly = step === 'busy';
        for (const button of buttons()) button.disabled = step === 'busy';
    }

    // `choose` adds the button for a gift whose Pokémon the player picks.
    function say(status = '', choose = false) {
        $('gift-status').textContent = status;
        $('gift-choose').hidden = !choose;
    }

    // As in K7QM-2XPD-9RTA
    const codeInBoxes = () => boxes.map((box, i) => (i === 4 || i === 8 ? '-' : '') + box.value).join('');

    // No code has a U.
    const charactersIn = text => text.normalize('NFKC').toUpperCase().replace(/[^0-9A-TV-Z]/g, '');

    // One character in each box from `at` on, over what is there
    function fill(text, at = 0) {
        for (const character of charactersIn(text)) {
            if (at < 12) boxes[at++].value = character;
        }
        boxes[Math.min(at, 11)].focus();
    }

    // What is typed or pasted in a box: a part of a code, or a text with a whole one in it
    async function enter(text, at) {
        say();
        if (text.length < 14 && charactersIn(text).length < 12) {
            fill(text, at);
            return;
        }
        const before = codeInBoxes();
        const code = await (await bridge).findCode(text);
        if (popUp.dataset.step !== 'closed' || codeInBoxes() !== before) return;  // Changed since
        if (code) fill(code);
        else askForCode('There is no gift code in this text.');
    }

    // It starts at the first empty box. In a full row, the next code replaces the old one.
    function askForCode(problem, choose = false) {
        setStep('closed', problem, choose);
        (choose ? $('gift-choose') : boxes.find(box => !box.value) || boxes[0]).focus();
    }

    // The opened side is only hidden, and a long note would keep the box tall.
    function startOver() {
        show.end();
        nextShow();
        for (const box of boxes) box.value = '';
        $('gift-from').textContent = $('gift-note').textContent = $('gift-lock').textContent = '';
        askForCode();
    }

    let ready = null;
    function nextShow() {
        ready = bridge.then(gift => gift.nextShow()).then(show.choose);
    }

    window.openGift = async function () {
        if (!popUp.open) popUp.showModal();
        if (['busy', 'show'].includes(popUp.dataset.step)) return;
        if (popUp.dataset.step === 'open') startOver();
        else {
            nextShow();
            askForCode($('gift-status').textContent, !$('gift-choose').hidden);
        }
        const before = codeInBoxes();
        const code = await (await bridge).codeInClipboard();
        // A newly copied code replaces what is left from the last time.
        if (!code || code === before || codeInBoxes() !== before || popUp.dataset.step !== 'closed') return;
        fill(code);
        askForCode();
    };

    // While the server answers, the pop-up stays, like the one that prepares a backup.
    window.closeGift = function () {
        if (popUp.dataset.step === 'show') show.skip();
        else if (popUp.dataset.step !== 'busy') popUp.close();
    };

    // The note and the names are only ever set as text.
    let last = null;
    window.showGift = function (answer) {
        const {problem, choose, name, level, shiny, sprite, art, note, from, unusable} = last = answer;
        if (!name) {
            show.end();
            askForCode(problem, choose);
            return;
        }
        $('gift-words').textContent = shiny ? 'Shiny Gift ' : 'Gift ';
        $('gift-name').textContent = name;
        $('gift-name').parentElement.classList.toggle('px-shiny', shiny);
        $('gift-level').textContent = `Lv ${level}`;
        $('gift-from').textContent = from ? `From ${from}` : '';
        $('gift-lock').textContent = unusable || '';
        $('gift-note').textContent = note;
        $('gift-note').classList.toggle('upright', /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]/.test(note));
        place(...(art || [0, 0, 96, 96, 96, 96]));
        picture.src = sprite || '';  // The present opens when it has loaded or failed.
    };

    // Center what the eye sees. A sprite has an empty edge, and `art` says where the Pokémon
    // is in it. It stands just behind the front of the present, whose edge is 41px up. A
    // very tall one stands lower, so that it stays clear of the frame.
    function place(x, y, width, height, fullWidth, fullHeight) {
        const size = 96 / Math.max(fullWidth, fullHeight);
        const feet = Math.min(37, 104 - height * size);
        const bottom = Math.round(feet - (fullHeight - y - height) * size);
        picture.style.left = `${Math.round(48 - (x + width / 2) * size)}px`;
        picture.style.bottom = `${bottom}px`;
        picture.style.setProperty('--rim', `${41 - bottom}px`);
        // It rises in 16 steps of whole pixels.
        picture.style.setProperty('--sunk', `${Math.ceil((feet + height * size - 41) / 16) * 16}px`);
    }

    function reveal({type}) {
        $('present').classList.toggle('no-sprite', type === 'error');
        const finish = () => {
            setStep('open');
            popUp.focus();  // No button is chosen yet. Enter closes it.
        };
        if (show.running) show.open(last, finish);
        else finish();
    }

    function onKeyDown(event) {
        const {key, target} = event;
        if (!popUp.open || event.isComposing || event.metaKey || event.ctrlKey || event.altKey) return;
        if (show.running && !show.landed && popUp.dataset.step !== 'busy') {  // Any key ends the show, and only that.
            if (!event.repeat) show.skip();
            event.preventDefault();
            return;
        }
        const at = boxes.indexOf(target);
        const row = at < 0 ? buttons() : boxes;
        const side = {ArrowLeft: -1, ArrowRight: 1}[key];
        if (key === 'Escape') window.closeGift();
        else if (key === 'Enter' && event.repeat) { /* Holding Enter acts once. */ }
        else if (key === 'Enter' && target === popUp) window.closeGift();
        else if (key === 'Enter' && at >= 0) $('gift-form').requestSubmit();
        else if (key === 'Backspace' && at >= 0) erase(boxes[at].value ? at : Math.max(at - 1, 0));
        else if (key === 'Delete' && at >= 0) erase(at);
        else if (key === 'ArrowDown') buttons().at(-1).focus();
        else if (key === 'ArrowUp') (at < 0 ? boxes.find(box => !box.value) || boxes[11] : target).focus();
        else if (side) row[row.indexOf(target) + side]?.focus();
        else return;
        event.preventDefault();
    }

    function erase(at) {
        if (boxes[at].readOnly) return;
        say();
        boxes[at].value = '';
        boxes[at].focus();
    }

    $('gift-form').addEventListener('submit', async event => {
        event.preventDefault();
        if (popUp.dataset.step !== 'closed') return;
        if (!boxes.every(box => box.value)) {
            askForCode();
            return;
        }
        setStep('busy', 'Asking the gift server…');
        await ready;  // Somebody can press Enter before the show has loaded.
        show.begin();
        (await bridge).openGift(codeInBoxes());
    });
    // The page makes every change itself, so that a box never has two characters. Undo does
    // nothing. Only an input method writes in the box, until it is done.
    let before = '';
    $('gift-code').addEventListener('beforeinput', event => {
        if (event.isComposing) return;
        event.preventDefault();
        const at = boxes.indexOf(event.target);
        if (event.data) enter(event.data, at);
        else if (event.inputType.startsWith('delete')) erase(at);
    });
    $('gift-code').addEventListener('compositionstart', ({target}) => { before = target.value; });
    $('gift-code').addEventListener('compositionend', ({data, target}) => {
        target.value = before;
        enter(data, boxes.indexOf(target));
    });
    // A click between two boxes leaves the cursor where it is.
    popUp.addEventListener('mousedown', event => {
        if (popUp.dataset.step !== 'open' && !event.target.closest('input, button')) event.preventDefault();
    });
    picture.addEventListener('load', reveal);
    picture.addEventListener('error', reveal);
    $('gift-again').addEventListener('click', startOver);
    $('gift-choose').addEventListener('click', async () => {
        const opened = await (await bridge).choosePokemon(codeInBoxes());
        say(opened ? 'Choose it in your browser, then press Open.' : 'The page could not be opened. The link is in your Discord message.', true);
        if (opened) buttons().at(-1).focus();
    });
    popUp.addEventListener('close', () => { if (!popUp.open) show.end(); });  // It can be open again by now.
    // A click on the shade closes it. Letting go of the mouse out there after selecting
    // text does not.
    let pressed = null;
    popUp.addEventListener('pointerdown', event => { pressed = event.target; });
    popUp.addEventListener('click', event => {
        // The buttons work as soon as the gift stands there.
        if (show.running && !(show.landed && event.target.closest('button'))) return show.skip();
        if ((event.target === popUp && pressed === popUp) || event.target.closest('[data-close]')) window.closeGift();
    });
    document.addEventListener('keydown', onKeyDown);
})();
