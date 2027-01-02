/* The Monthly Challenge window. Python calls showChallenge() with one payload and
 * waits for one decision. The page asks before it answers: Accept and Reject open
 * the pop-up at the foot of the page, and only its buttons may call decide().
 *
 * Everything on the page comes from the payload, so it is built from DOM nodes
 * and never from HTML.
 */

(function () {
    'use strict';

    const TYPES = [
        'Normal', 'Fire', 'Water', 'Electric', 'Grass', 'Ice', 'Fighting', 'Poison', 'Ground',
        'Flying', 'Psychic', 'Bug', 'Rock', 'Ghost', 'Dragon', 'Dark', 'Steel', 'Fairy',
    ];

    const page = document.getElementById('page');
    const scrim = document.getElementById('scrim');
    let bridge = null, shown = null, asked = null, opener = null;

    const $ = (id) => document.getElementById(id);
    const el = (tag, className = '', ...kids) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        node.append(...kids.flat(Infinity).filter(kid => kid !== null && kid !== undefined && kid !== false));
        return node;
    };

    // A name in gold foil when the Pokémon is shiny. The words for screen readers come first.
    const nameNode = (name, shiny) => shiny
        ? el('span', 'px-shiny', el('span', 'sr-only', 'Shiny '), name)
        : el('span', '', name);

    /* ---- The stage ---- */

    // Whole sizes keep the pixels square: twice as large, or as it is. The Pokémon
    // stands on the ground, wherever it is in its picture — as in the Pokémon PC.
    function fitPortrait() {
        const image = $('sprite');
        const {naturalWidth: width, naturalHeight: height} = image;
        const room = $('mc-stage').clientHeight;
        if (!width || !room || !shown?.sprite) return;
        const [x, y, w, h] = shown.sprite.art || [0, 0, width, height];
        const scale = 2 * h <= room ? 2 : Math.min(1, room / h);
        const feet = Math.max(0, Math.min(16, room - h * scale));
        image.style.width = `${width * scale}px`;
        image.style.marginLeft = `${(width / 2 - x - w / 2) * scale}px`;
        image.style.marginBottom = `${feet - (height - y - h) * scale}px`;
        image.style.imageRendering = scale < 1 ? 'auto' : '';
    }

    function setSprite() {
        const image = $('sprite');
        if (!shown?.sprite) { image.removeAttribute('src'); return; }
        const type = TYPES.includes(shown.sprite.type) ? shown.sprite.type : 'Normal';
        $('mc-stage').style.setProperty('--ground', `var(--type-${type.toLowerCase()})`);
        image.onload = fitPortrait;
        image.src = shown.sprite.url;
    }

    /* ---- The words ---- */

    // The one shown is the owned Pokémon when there is one, the challenge's otherwise.
    function paintDetails() {
        const details = $('details');
        if (shown.owned) {
            const owned = shown.owned_details;
            let lead;
            if (owned.name && owned.name !== shown.species) {
                lead = el('p', 'lead', 'Such a milestone! Your ');
                lead.append(nameNode(shown.species, owned.shiny), ' has evolved to ');
                lead.append(nameNode(owned.name, owned.shiny), '!');
            } else {
                lead = el('p', 'lead', 'You already have this month\u2019s ');
                lead.append(nameNode(owned.name, owned.shiny), '!');
            }
            const facts = el('dl', 'facts');
            for (const [name, value] of [['Level', owned.level], ['Pokémon Defeated', owned.defeated]]) {
                facts.append(el('div', '', el('dt', '', name), el('dd', '', String(value))));
            }
            details.replaceChildren(lead, facts);
            return;
        }
        const words = shown.description
            ? shown.description.split('\n').map((line) => el('p', 'px-book', line))
            : [el('p', '', 'A special Pokémon awaits you!')];
        details.replaceChildren(...words);
    }

    // The star line: see this month's Pokémon where it lives, in the PC.
    function paintStar() {
        const star = $('star');
        const owned = shown.owned_details;
        if (!shown.owned || !shown.star || !owned) {
            star.classList.add('hidden');
            return;
        }
        star.classList.remove('hidden');
        star.replaceChildren('What are you waiting for? Visit your star of the month, ');
        const link = el('button', 'px-link', nameNode(owned.name, owned.shiny));
        link.type = 'button';
        link.addEventListener('click', () => bridge.openStar(shown.star));
        star.append(link, '!');
    }

    // The season that decorates the stage, from today's month.
    const seasonName = () => {
        const month = new Date().getMonth();  // 0 is January
        return month === 11 || month <= 1 ? 'winter'
            : month <= 4 ? 'spring'
            : month <= 7 ? 'summer' : 'autumn';
    };
    const SEASON_COLORS = {
        winter: ['#ffffff', '#eef3f8', '#dfe8f1'],
        spring: ['#7cbf5f', '#6aa84f', '#8fce6b', '#5c9a44'],
        autumn: ['#b5442a', '#c1502e', '#a8552f', '#8b4a2b'],
    };

    // Columns of pixel squares drop down the stage, swaying as they fall.
    function paintSeason() {
        const stage = $('mc-stage');
        const old = stage.querySelector('.season');
        if (old) old.remove();
        if (!shown?.sprites) return;
        const kind = seasonName();
        const layer = el('div', `season season-${kind}`);
        layer.setAttribute('aria-hidden', 'true');
        if (kind === 'summer') {
            layer.append(el('i', 'rays'), el('i', 'sun'));
        } else {
            const colors = SEASON_COLORS[kind];
            for (let n = 0; n < 14; n += 1) {
                const drop = el('i', 'drop');
                drop.style.setProperty('--x', `${8 + Math.round(Math.random() * 11) * 16}px`);
                drop.style.setProperty('--size', `${3 + Math.round(Math.random())}px`);
                drop.style.setProperty('--color', colors[Math.floor(Math.random() * colors.length)]);
                drop.style.setProperty('--fall', `${(5 + Math.random() * 4).toFixed(2)}s`);
                drop.style.setProperty('--delay', `${(-Math.random() * 9).toFixed(2)}s`);
                drop.style.setProperty('--sway', `${(1.2 + Math.random() * 1.4).toFixed(2)}s`);
                drop.style.setProperty('--sidestep',
                    `${Math.random() < 0.5 ? '-' : ''}${3 + Math.round(Math.random() * 2)}px`);
                layer.append(drop);
            }
        }
        stage.append(layer);
    }

    function paint() {
        const title = $('challenge-title');
        title.replaceChildren(`It\u2019s ${shown.month}! This month\u2019s Pokémon is... `);
        title.append(nameNode(shown.species, shown.shiny), '!!');
        setSprite();
        paintDetails();
        $('accept').disabled = !shown.accept_enabled;
        $('reject').disabled = !shown.reject_enabled;
        paintStar();
        paintSeason();
        fitPortrait();
    }

    // The window follows the size of its content.
    const fit = () => {
        if (shown) {
            const box = page.getBoundingClientRect();
            bridge.fit(Math.ceil(box.width), Math.ceil(box.height));
        }
    };
    new ResizeObserver(fit).observe(page);

    window.showChallenge = (payload) => {
        shown = payload;
        hideConfirm();
        paint();
        requestAnimationFrame(() => requestAnimationFrame(fit));
    };

    /* ---- The confirmations ---- */

    // One pop-up at a time: the question over the dimmed page. Escape and a click
    // outside close it, back to the window.
    function showConfirm(kind) {
        asked = kind;
        opener = $(kind);
        const words = shown.confirm[kind];
        $('confirm-title').textContent = words.title;
        $('confirm-text').textContent = words.text;
        $('confirm-cancel').textContent = words.cancel;
        const ok = $('confirm-ok');
        ok.textContent = words.ok;
        ok.className = `px-button ${words.tone}`;
        scrim.classList.remove('hidden');
        $('confirm-cancel').focus();
    }

    function hideConfirm() {
        asked = null;
        scrim.classList.add('hidden');
        // The keyboard goes back to the button that asked, not to the page.
        if (opener && !opener.disabled) opener.focus();
        opener = null;
    }

    // While the confirmation is open the keyboard stays inside it: Tab cycles
    // between its two buttons and never reaches the window's buttons under the
    // dimmed page.
    scrim.addEventListener('keydown', (event) => {
        if (event.key !== 'Tab' || scrim.classList.contains('hidden')) return;
        event.preventDefault();
        const next = document.activeElement === $('confirm-cancel')
            ? $('confirm-ok') : $('confirm-cancel');
        next.focus();
    });

    function answer(kind) {
        if (asked !== kind) return;
        hideConfirm();
        bridge.decide(kind);
    }

    /* ---- What the player can do ---- */

    $('accept').addEventListener('click', () => { if (!$('accept').disabled) showConfirm('accept'); });
    $('reject').addEventListener('click', () => { if (!$('reject').disabled) showConfirm('reject'); });
    $('close').addEventListener('click', () => bridge.close());
    $('discord').addEventListener('click', () => bridge.openDiscord());
    $('confirm-cancel').addEventListener('click', hideConfirm);
    $('confirm-ok').addEventListener('click', () => answer(asked));
    scrim.addEventListener('click', (event) => { if (event.target === scrim) hideConfirm(); });

    document.addEventListener('keydown', (event) => {
        if (event.key !== 'Escape' || event.defaultPrevented || event.isComposing) return;
        event.preventDefault();
        if (asked) hideConfirm();
        else bridge.close();
    });

    new QWebChannel(qt.webChannelTransport, (channel) => {
        bridge = channel.objects.monthly;
        bridge.ready();
    });
})();
