/* The Monthly Challenge notices ("Accepted!" / "Rejected!"). Python calls
 * showNotice() with one payload; the page shows it and its one button dismisses
 * the window.
 *
 * Everything on the page comes from the payload, so it is built from DOM nodes
 * and never from HTML. The stage and the seasons are the same as the window's
 * and announcement's pages; change the three together.
 */

(function () {
    'use strict';

    const TYPES = [
        'Normal', 'Fire', 'Water', 'Electric', 'Grass', 'Ice', 'Fighting', 'Poison', 'Ground',
        'Flying', 'Psychic', 'Bug', 'Rock', 'Ghost', 'Dragon', 'Dark', 'Steel', 'Fairy',
    ];

    const page = document.getElementById('page');
    let bridge = null, shown = null;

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
        : el('b', '', name);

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

    /* ---- The season, the same as the sibling pages ---- */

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

    /* ---- The words ---- */

    // "Ankimon → Profile → Monthly Challenge" stands bold in both notices.
    const pathBold = () => el('b', '', 'Ankimon \u2192 Profile \u2192 Monthly Challenge');

    function paint() {
        const accepted = shown.kind === 'accepted';
        $('notice-title').textContent =
            accepted ? 'Monthly Challenge Accepted!' : 'Monthly Challenge Rejected!';
        setSprite();
        paintSeason();

        const words = $('words');
        if (accepted) {
            const lead = el('p', '', 'Congrats, you\u2019ve successfully received ');
            lead.append(nameNode(shown.name, shown.shiny),
                el('b', '', ` Lvl. ${shown.level}`), '!');
            const tip = el('p', '', 'Tip: Check your progress at ');
            tip.append(pathBold(),
                ' to see your dedication in action!');
            words.replaceChildren(lead, tip);
            $('dismiss').textContent = 'Let\u2019s go!';
        } else {
            const words1 = el('p', '', 'No problem! If you ever change your mind or decide to take the Tauros by the horns, head to ');
            words1.append(pathBold(),
                ' to reclaim this month\u2019s Pok\u00e9mon. Happy Ankimoning!');
            words.replaceChildren(words1);
            $('dismiss').textContent = 'Alright!';
        }
        fitPortrait();
    }

    // The window follows the size of its content, middle-aligned on the screen.
    const fit = () => {
        if (shown) {
            const box = page.getBoundingClientRect();
            bridge.fit(Math.ceil(box.width), Math.ceil(box.height));
        }
    };
    new ResizeObserver(fit).observe(page);

    window.showNotice = (payload) => {
        shown = payload;
        paint();
        requestAnimationFrame(() => requestAnimationFrame(fit));
    };

    /* ---- What the player can do ---- */

    $('dismiss').addEventListener('click', () => bridge.close());

    new QWebChannel(qt.webChannelTransport, (channel) => {
        bridge = channel.objects.notice;
        bridge.ready();
    });
})();
