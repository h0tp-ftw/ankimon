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
    let bannerState = null;  // null, "resume" or "forget".

    const call = (method, ...args) => new Promise((done) => {
        if (bridge && bridge[method]) bridge[method](...args, (answer) => done(answer || {}));
        else done({});
    });

    /* What the page answers goes to the toast at the top, never in the box. */
    let toastTimer = null;
    const notify = (message, isError) => {
        const toast = $('toast');
        toast.replaceChildren(...[message].flat());
        toast.classList.toggle('error', Boolean(isError));
        toast.classList.add('visible');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove('visible'), 3200);
    };

    /* The window holds the box's natural height, or — when the PC window is
       shorter — clamps it, and the content scrolls inside (see #trade-scroll).
       The content wrapper is measured, so the report never depends on how
       much room the window happens to give. */
    const fit = () => {
        const chrome =
            10   // the box's padding above
            + 14 // the gap between the head and the scrolling part
            + 14 // the box's padding below
            + document.querySelector('.trade-head').offsetHeight;
        call('fit', Math.ceil(chrome + $('trade-scroll-content').scrollHeight));
    };
    new ResizeObserver(fit).observe($('trade-scroll-content'));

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
        const answer = await call('getTradeCode', legacy);
        if (answer.code !== undefined) $('your-code').value = answer.code;
    }

    async function generate() {
        if (busy) return;
        busy = true;
        try {
            const answer = await call('generatePasswords', $('their-code').value.trim(), legacy);
            if (!answer.ok) {
                notify(answer.message, true);
                return;
            }
            $('your-password').value = answer.my_part || '';
            $('code-step').hidden = true;
            $('password-step').hidden = false;
            $('their-password').focus();
            fit();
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
                notify(answer.message, true);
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
        // A saved trade closes the window; anything else keeps it open.
        await call('doTrade');
    }

    async function copyField(field) {
        const answer = await call('copyToClipboard', $(field).value);
        notify(answer.ok ? 'Trade code copied to clipboard!' : 'The trade code could not be copied.', !answer.ok);
    }

    async function saveTrade() {
        if (busy) return;
        busy = true;
        try {
            const answer = await call('saveTrade', $('their-password').value.trim());
            notify(answer.ok ? 'Trade saved for later.' : (answer.message || 'The trade could not be saved.'), !answer.ok);
        } finally {
            busy = false;
        }
    }

    function applyHeadsUp(closed) {
        const box = $('know-box');
        box.classList.toggle('closed', closed);
        box.querySelector('use').setAttribute('href', closed ? '#icon-plus' : '#icon-minus');
        $('know-toggle').setAttribute(
            'aria-label', closed ? 'Expand the heads-up' : 'Minimize the heads-up'
        );
        fit();
    }

    function toggleHeadsUp() {
        const closed = !$('know-box').classList.contains('closed');
        applyHeadsUp(closed);
        call('setWarningHidden', closed);
    }

    async function openWishlist() {
        // The trade window closes (the exchange stays saved) and Settings
        // opens at the Item Wishlist, with its Add pop-up ready.
        await call('openWishlist');
    }

    /* The trade that stopped halfway: continue it, or take it out of the save. */
    function showBanner(pending) {
        bannerState = 'resume';
        $('resume-text').textContent = `Continue trading for ${pending.partner_name}?`;
        $('resume-yes').textContent = 'Yes';
        $('resume-no').textContent = 'Cancel trade';
        $('resume').hidden = false;
        fit();
    }

    function askToRemove() {
        bannerState = 'forget';
        $('resume-text').textContent = 'Permanently remove trade from memory?';
        $('resume-yes').textContent = 'I\u2019m sure';
        $('resume-no').textContent = 'No';
        fit();
    }

    function hideBanner() {
        bannerState = null;
        $('resume').hidden = true;
        fit();
    }

    async function bannerYes() {
        if (busy) return;
        if (bannerState === 'forget') {
            const answer = await call('forgetTrade');
            if (answer.ok) hideBanner();
            return;
        }
        busy = true;
        try {
            const answer = await call('resumeTrade');
            if (!answer.ok) {
                notify(answer.message, true);
                return;
            }
            $('their-code').value = answer.their_code || '';
            $('your-password').value = answer.my_part || '';
            $('their-password').value = answer.partner_password || '';
            $('code-step').hidden = true;
            $('password-step').hidden = false;
            hideBanner();
            previewTheir();
        } finally {
            busy = false;
        }
    }

    function bannerNo() {
        if (bannerState === 'resume') askToRemove();
        else hideBanner();
    }

    function wire() {
        // Nothing is usable until a bridge has answered: a page without one
        // stays quiet and empty rather than showing a plausible trade.
        for (const control of document.querySelectorAll('button, input')) {
            control.disabled = true;
        }
        $('close').addEventListener('click', () => call('closeWindow'));
        $('know-toggle').addEventListener('click', toggleHeadsUp);
        $('wishlist-here').addEventListener('click', openWishlist);
        // A click anywhere on the row works the checkbox; the event reaches
        // the row once, however the click got there.
        $('legacy-row').addEventListener('click', () => toggleLegacy());
        $('their-code').addEventListener('input', previewTheir);
        $('generate').addEventListener('click', generate);
        $('perform').addEventListener('click', perform);
        $('save-trade').addEventListener('click', saveTrade);
        $('resume-yes').addEventListener('click', bannerYes);
        $('resume-no').addEventListener('click', bannerNo);
        $('confirm-ok').addEventListener('click', doTrade);
        $('confirm').addEventListener('close', fit);
        for (const button of document.querySelectorAll('[data-close]')) {
            button.addEventListener('click', () => button.closest('dialog')?.close());
        }
        $('copy-your').addEventListener('click', () => copyField('your-code'));
        $('copy-your-password').addEventListener('click', () => copyField('your-password'));
    }

    async function initialize() {
        const answer = await call('getTrade');
        if (!answer.ok) {
            notify(answer.message || 'The trade window could not be opened.', true);
            return;
        }
        for (const control of document.querySelectorAll('button, input')) {
            control.disabled = false;
        }
        showSprites = answer.show_sprites !== false;
        document.body.classList.toggle('ankimon-sprites-hidden', !showSprites);
        if (answer.warning_hidden) {
            // Closed from the save: no slide on the way in.
            $('know-box').classList.add('still', 'closed');
            $('know-box').querySelector('use').setAttribute('href', '#icon-plus');
            requestAnimationFrame(() => $('know-box').classList.remove('still'));
        }
        paintName($('your-name'), $('your-shiny'), answer.name, answer.shiny);
        $('your-code').value = answer.code || '';
        $('your-stage').style.setProperty('--ground', typeColor(answer.ground));
        showBall(showSprites);
        if (answer.pending) showBanner(answer.pending);
        fit();
        await setSprite($('your-sprite'), answer.sprite, answer.art);
        fit();
    }

    wire();
    // Without the WebChannel transport there is no bridge, and the page says
    // so instead of trading anything.
    if (typeof qt !== 'undefined' && qt.webChannelTransport) {
        new QWebChannel(qt.webChannelTransport, (channel) => {
            bridge = channel.objects.trade;
            initialize();
        });
    } else {
        initialize();
    }
})();
