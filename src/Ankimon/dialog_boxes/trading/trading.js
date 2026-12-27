/* The trade window's page: two stages, the trade codes and the password
   exchange. Everything that decides what a trade does lives in Python
   (trading.py); the page only shows it and asks for the next step. */

(() => {
    'use strict';

    const $ = (id) => document.getElementById(id);

    let bridge = null;
    let legacy = false;
    let showSprites = true;
    let busy = false;

    const call = (method, ...args) => new Promise((done) => {
        if (bridge && bridge[method]) bridge[method](...args, (answer) => done(answer || {}));
        else done({});
    });

    /* The dialogue box is the page's one explanation and the line it answers on. */
    const DEFAULT_MAIN = 'Swap this Pokémon with one from another player.';
    const DEFAULT_DETAIL = 'Codes and passwords go through your own chat.';
    let standingDetail = DEFAULT_DETAIL;
    const say = (message) => {
        $('dialogue-main').textContent = message || DEFAULT_MAIN;
        $('dialogue-detail').textContent = message ? '' : standingDetail;
    };

    const typeColor = (type) => `var(--type-${(type || 'Normal').toLowerCase()})`;

    function placeSprite(image, art) {
        const room = image.parentElement.clientHeight;
        const {naturalWidth: width, naturalHeight: height} = image;
        if (!width || !room) return;
        const [x, y, w, h] = art || [0, 0, width, height];
        const scale = 2 * h <= room ? 2 : Math.min(1, room / h);
        image.style.width = `${width * scale}px`;
        image.style.marginLeft = `${(width / 2 - x - w / 2) * scale}px`;
        image.style.marginBottom = `${Math.max(0, Math.min(16, room - h * scale)) - (height - y - h) * scale}px`;
        image.style.imageRendering = scale < 1 ? 'auto' : '';
    }

    function clearSprite(image) {
        image.removeAttribute('src');
        image.style.width = image.style.marginLeft = image.style.marginBottom = '';
    }

    async function setSprite(image, url, art) {
        if (!url) {
            clearSprite(image);
            return;
        }
        if (image.getAttribute('src') === url) return placeSprite(image, art);
        await new Promise((done) => {
            image.onload = () => { image.onload = null; done(); };
            image.onerror = () => { image.onload = image.onerror = null; clearSprite(image); done(); };
            image.src = url;
        });
        placeSprite(image, art);
    }

    const showBall = (visible) => {
        // An SVG element has no `hidden` property: set the attribute itself,
        // so the stylesheet's svg[hidden] rule applies.
        if (visible) $('their-ball').removeAttribute('hidden');
        else $('their-ball').setAttribute('hidden', '');
    };

    function paintName(nameElement, shinyElement, name, shiny) {
        nameElement.textContent = name || '';
        shinyElement.hidden = !shiny;
        nameElement.classList.toggle('px-shiny', !!shiny);
    }

    let previewToken = 0;

    async function previewTheir() {
        // Typing is faster than the answers: only the last one may paint.
        const token = ++previewToken;
        const answer = await call('previewTheirCode', $('their-code').value);
        if (token !== previewToken) return;
        if (!answer.ok) {
            paintName($('their-name'), $('their-shiny'), '', false);
            showBall(showSprites);
            await setSprite($('their-sprite'), null);
            return;
        }
        paintName($('their-name'), $('their-shiny'), answer.display_name, answer.shiny);
        showBall(false);
        await setSprite($('their-sprite'), answer.sprite, answer.art);
    }

    async function toggleLegacy() {
        legacy = !legacy;
        const sw = $('legacy');
        sw.setAttribute('aria-checked', String(legacy));
        sw.firstElementChild.textContent = legacy ? 'On' : 'Off';
        standingDetail = legacy
            ? 'Trades with older versions of Ankimon.'
            : DEFAULT_DETAIL;
        say();
        const answer = await call('getTradeCode', legacy);
        if (answer.code !== undefined) $('your-code').value = answer.code;
    }

    async function generate() {
        if (busy) return;
        busy = true;
        try {
            const answer = await call('generatePasswords', $('their-code').value.trim(), legacy);
            if (!answer.ok) {
                say(answer.message);
                return;
            }
            $('your-password').value = answer.my_part || '';
            $('code-step').hidden = true;
            $('password-step').hidden = false;
            say();
            $('their-password').focus();
        } finally {
            busy = false;
        }
    }

    async function perform() {
        if (busy) return;
        busy = true;
        try {
            const answer = await call('performTrade', $('their-password').value.trim());
            if (!answer.ok) {
                say(answer.message);
                return;
            }
            $('confirm-text').textContent = answer.confirm || '';
            $('confirm').showModal();
        } finally {
            busy = false;
        }
    }

    async function doTrade() {
        $('confirm').close();
        say();
        // A saved trade closes the window; anything else keeps it open.
        await call('doTrade');
    }

    async function copyField(field) {
        const answer = await call('copyToClipboard', $(field).value);
        say(answer.ok ? 'Trade code copied to clipboard!' : 'The trade code could not be copied.');
    }

    function wire() {
        // Nothing is usable until a bridge has answered: a page without one
        // stays quiet and empty rather than showing a plausible trade.
        for (const control of document.querySelectorAll('button, input')) {
            control.disabled = true;
        }
        $('close').addEventListener('click', () => call('closeWindow'));
        // A click anywhere on the row works the switch; the event reaches the
        // row once, however the click got there.
        $('legacy-row').addEventListener('click', () => toggleLegacy());
        $('their-code').addEventListener('input', previewTheir);
        $('generate').addEventListener('click', generate);
        $('perform').addEventListener('click', perform);
        $('confirm-ok').addEventListener('click', doTrade);
        $('confirm').addEventListener('close', () => say());
        for (const button of document.querySelectorAll('[data-close]')) {
            button.addEventListener('click', () => button.closest('dialog')?.close());
        }
        $('copy-your').addEventListener('click', () => copyField('your-code'));
        $('copy-your-password').addEventListener('click', () => copyField('your-password'));
    }

    async function initialize() {
        const answer = await call('getTrade');
        if (!answer.ok) {
            say(answer.message || 'The trade window could not be opened.');
            return;
        }
        for (const control of document.querySelectorAll('button, input')) {
            control.disabled = false;
        }
        showSprites = answer.show_sprites !== false;
        paintName($('your-name'), $('your-shiny'), answer.name, answer.shiny);
        $('your-code').value = answer.code || '';
        $('your-stage').style.setProperty('--ground', typeColor(answer.ground));
        showBall(showSprites);
        await setSprite($('your-sprite'), answer.sprite, answer.art);
    }

    wire();
    // Without the WebChannel transport there is no bridge, and the page says
    // so instead of trading anything. The stand-in bridge for checking the
    // look in a plain browser is harness/dev/trading_preview.py.
    if (typeof qt !== 'undefined' && qt.webChannelTransport) {
        new QWebChannel(qt.webChannelTransport, (channel) => {
            bridge = channel.objects.trade;
            initialize();
        });
    } else {
        initialize();
    }
})();
