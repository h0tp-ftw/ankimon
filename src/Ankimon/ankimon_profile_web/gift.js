// The pop-up on Profile that opens a gift code. gift_bridge.py asks the server and saves
// the Pokémon. Its answer comes to showGift.

(function () {
    'use strict';

    const $ = id => document.getElementById(id);
    const popUp = $('gift-dialog');
    const text = $('gift-text');
    const picture = $('gift-picture');
    // The buttons that show now
    const buttons = () => Array.from(popUp.querySelectorAll(popUp.dataset.step === 'open' ? '#gift-opened button' : '#gift-form button'));
    // profile.js connects it once the page has its channel.
    const bridge = new Promise(resolve => { window.connectGift = resolve; });

    // "closed" is a present with the form under it, "busy" waits for the server.
    function setStep(step, status = '') {
        popUp.dataset.step = step;
        $('gift-status').textContent = status;
        text.readOnly = step === 'busy';
        for (const button of buttons()) button.disabled = step === 'busy';
    }

    // The next paste replaces what is there.
    function askForCode(problem) {
        setStep('closed', problem);
        text.focus();
        text.select();
    }

    // The opened side is only hidden, and a long note would keep the box tall.
    function startOver() {
        text.value = $('gift-from').textContent = $('gift-note').textContent = '';
        askForCode();
    }

    window.openGift = async function () {
        if (!popUp.open) popUp.showModal();
        if (popUp.dataset.step === 'busy') return;
        if (popUp.dataset.step === 'open') startOver();
        else askForCode($('gift-status').textContent);
        const before = text.value;
        const code = await (await bridge).codeInClipboard();
        // A newly copied code replaces what is left from the last time.
        if (!code || before.includes(code) || text.value !== before || popUp.dataset.step !== 'closed') return;
        text.value = code;
        askForCode();
    };

    // While the server answers, the pop-up stays, like the one that prepares a backup.
    window.closeGift = function () {
        if (popUp.dataset.step !== 'busy') popUp.close();
    };

    // The note and the names are only ever set as text.
    window.showGift = function ({problem, name, level, shiny, sprite, art, note, from}) {
        if (!name) {
            askForCode(problem);
            return;
        }
        $('gift-words').textContent = shiny ? 'Shiny Gift ' : 'Gift ';
        $('gift-name').textContent = name;
        $('gift-name').parentElement.classList.toggle('px-shiny', shiny);
        $('gift-level').textContent = `Lv ${level}`;
        $('gift-from').textContent = from ? `From ${from}` : '';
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
        setStep('open');
        popUp.focus();  // No button is chosen yet. Enter closes it.
    }

    function onKeyDown(event) {
        const {key, target} = event;
        if (!popUp.open || event.isComposing || event.metaKey || event.ctrlKey || event.altKey) return;
        const row = buttons();
        const side = {ArrowLeft: -1, ArrowRight: 1}[key];
        if (key === 'Escape') window.closeGift();
        else if (key === 'Enter' && event.repeat) { /* Holding Enter acts once. */ }
        else if (key === 'Enter' && target === popUp) window.closeGift();
        else if (key === 'Enter' && target === text) $('gift-form').requestSubmit();
        else if (target === text && !(key === 'ArrowDown' && text.selectionEnd === text.value.length)) return;
        else if (key === 'ArrowDown') row.at(-1).focus();
        else if (key === 'ArrowUp') text.focus();
        else if (side) row[row.indexOf(target) + side]?.focus();
        else return;
        event.preventDefault();
    }

    $('gift-form').addEventListener('submit', async event => {
        event.preventDefault();
        if (popUp.dataset.step !== 'closed') return;
        setStep('busy', 'Asking the gift server…');
        (await bridge).openGift(text.value);
    });
    text.addEventListener('input', () => { $('gift-status').textContent = ''; });
    picture.addEventListener('load', reveal);
    picture.addEventListener('error', reveal);
    $('gift-again').addEventListener('click', startOver);
    // A click on the shade closes it. Letting go of the mouse out there after selecting
    // text does not.
    let pressed = null;
    popUp.addEventListener('pointerdown', event => { pressed = event.target; });
    popUp.addEventListener('click', event => {
        if ((event.target === popUp && pressed === popUp) || event.target.closest('[data-close]')) window.closeGift();
    });
    document.addEventListener('keydown', onKeyDown);
})();
