// Plays a show over the whole window when a gift opens. gift.js starts it, and gift_bridge.py
// says which one it is. A show is one file in this folder:
//
//   GiftShow.add('name', {
//       title: 'What it is',
//       cell: 3,                    // Size of one pixel of its picture, in px of the window (2, 3 or 4)
//       async load(stage) {},       // Get sprites. Runs once, when the player presses Open.
//       wait(stage, t, n) {},       // Every picture while the server answers. A loop: 0.2 to 20 seconds.
//       open(stage, t, n) {},       // Every picture once the gift is here. t = ms since then, n = its number.
//       still(stage) {},            // The picture behind the gift window at the end.
//       rest(stage, t, n) {},       // From then on, slowly and for as long as the window is open: it lives on.
//   });
//
// `open` calls stage.words() when the name and the note may appear, stage.land() when the Pokémon
// is at stage.rest, from where the page shows it and the present, and stage.done() at the end.
// A click or a key skips to there. `still` must look like the last picture and the first of `rest`.
// There are 24 pictures a second, 12 in `rest`, and every one is drawn, in order, so a show may keep
// state from one to the next. Every canvas is empty at the start of each picture.
//
// It has to work without sprites, in light mode, and from 420x640 to 1920x1080. No part of the
// window may change between light and dark more than three times a second.
window.GiftShow = (() => {
    'use strict';
    const TICK = 1000 / 24, REST = 1000 / 12;
    const $ = id => document.getElementById(id);
    const shows = {}, scripts = {};
    let stage = null;
    let chosen = null;

    const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
    const lerp = (from, to, k) => from + (to - from) * k;
    const canvas = (width, height) => Object.assign(document.createElement('canvas'), {width: Math.max(1, Math.ceil(width)), height: Math.max(1, Math.ceil(height))});
    const context = target => Object.assign(target.getContext('2d', {willReadFrequently: false}), {imageSmoothingEnabled: false});
    // null if there is none. A show must not wait for a picture forever.
    const picture = src => new Promise(resolve => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = () => resolve(null);
        setTimeout(resolve, 3000, null);
        if (src) image.src = src; else resolve(null);
    });
    // A page can't read the pixels of a file, so Python hands it over as a data URL.
    const sprite = async path => picture(await Promise.race([
        GiftShow.getFile(path), new Promise(resolve => setTimeout(resolve, 3000)),
    ]));

    const ease = {
        in: k => k * k, out: k => 1 - (1 - k) ** 2, inOut: k => (k < 0.5 ? 2 * k * k : 1 - 2 * (1 - k) ** 2),
        in3: k => k ** 3, out3: k => 1 - (1 - k) ** 3,
        back: k => 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2,
        bounce: k => (k < 0.3636 ? 7.5625 * k * k : k < 0.7273 ? 7.5625 * (k -= 0.5455) * k + 0.75 : k < 0.9091 ? 7.5625 * (k -= 0.8182) * k + 0.9375 : 7.5625 * (k -= 0.9545) * k + 0.984),
        elastic: k => (k <= 0 ? 0 : k >= 1 ? 1 : 2 ** (-10 * k) * Math.sin((k * 10 - 0.75) * 2.0944) + 1),
    };
    const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);

    // The part of a picture that isn't empty, on a canvas of its own
    function trim(image, box) {
        const whole = canvas(image.width, image.height), g = whole.getContext('2d', {willReadFrequently: true});
        g.drawImage(image, 0, 0);
        const {data} = g.getImageData(0, 0, whole.width, whole.height);
        let [left, top, right, bottom] = box ? [box[0], box[1], box[0] + box[2], box[1] + box[3]] : [whole.width, whole.height, 0, 0];
        if (!box) for (let i = 3; i < data.length; i += 4) if (data[i] > 20) {
            const x = (i >> 2) % whole.width, y = Math.floor((i >> 2) / whole.width);
            [left, top, right, bottom] = [Math.min(left, x), Math.min(top, y), Math.max(right, x + 1), Math.max(bottom, y + 1)];
        }
        if (right <= left) return null;
        const cut = canvas(right - left, bottom - top);
        context(cut).drawImage(whole, -left, -top);
        return cut;
    }

    // The same shape in one color
    function tinted(image, color, amount = 1) {
        const copy = canvas(image.width, image.height), g = context(copy);
        g.drawImage(image, 0, 0);
        g.globalCompositeOperation = 'source-atop';
        g.globalAlpha = amount;
        g.fillStyle = color;
        g.fillRect(0, 0, copy.width, copy.height);
        return copy;
    }

    // Twice as large each time, with the steps of slanted edges made finer (Scale2x)
    function smooth(image, times = 1) {
        const {width, height} = image, own = canvas(width, height), larger = canvas(width * 2, height * 2);
        own.getContext('2d', {willReadFrequently: true}).drawImage(image, 0, 0);
        const from = new Uint32Array(own.getContext('2d').getImageData(0, 0, width, height).data.buffer);
        const picture = new ImageData(width * 2, height * 2), to = new Uint32Array(picture.data.buffer);
        const at = (x, y) => (x < 0 || y < 0 || x >= width || y >= height ? 0 : from[y * width + x]);
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
            const [mid, up, left, right, down] = [at(x, y), at(x, y - 1), at(x - 1, y), at(x + 1, y), at(x, y + 1)], i = (y * width * 2 + x) * 2, open = up !== down && left !== right;
            to[i] = open && left === up ? left : mid;
            to[i + 1] = open && up === right ? right : mid;
            to[i + width * 2] = open && left === down ? left : mid;
            to[i + width * 2 + 1] = open && down === right ? right : mid;
        }
        larger.getContext('2d').putImageData(picture, 0, 0);
        return times > 1 ? smooth(larger, times - 1) : larger;
    }

    const partOf = (selector, width = 80, height = 66) => picture(`data:image/svg+xml,${encodeURIComponent(new XMLSerializer().serializeToString($('present').querySelector(selector))
        .replace('<svg', `<svg width="${width}" height="${height}" shape-rendering="crispEdges"`))}`);

    function rectOf(element) {
        const {left, top, width, height} = element.getBoundingClientRect();
        return {x: left, y: top, w: width, h: height};
    }

    function makeStage(show) {
        const popUp = $('gift-dialog'), box = popUp.querySelector('.px-box'), cell = show.cell || 3;
        const [w, h] = [innerWidth, innerHeight];
        const layers = [];
        const layer = (over, size = cell) => {
            const target = canvas(w / size, h / size);
            target.className = 'gift-layer';
            target.setAttribute('aria-hidden', 'true');
            target.style.cssText = `width: ${target.width * size}px; height: ${target.height * size}px; z-index: ${over ? 3 : 1}`;
            if (!it.ended) popUp.append(target);  // A `load` can still be busy then.
            const g = context(target);
            layers.push({target, g, over});
            return g;
        };
        const style = getComputedStyle(document.body);
        const probe = canvas(1, 1).getContext('2d', {willReadFrequently: true});
        const rgb = color => {  // 'gift', 'reward', 'bg-dark', '#rrggbb', ...  as [r, g, b]
            probe.clearRect(0, 0, 1, 1);
            probe.fillStyle = style.getPropertyValue(`--${color}`).trim() || color;
            probe.fillRect(0, 0, 1, 1);
            return [...probe.getImageData(0, 0, 1, 1).data].slice(0, 3);
        };
        const mix = (one, two, k) => {  // k = 0 is `one`
            const [a, b] = [one, two].map(color => (Array.isArray(color) ? color : rgb(color)));
            return `rgb(${a.map((part, i) => Math.round(lerp(part, b[i], k))).join()})`;
        };
        let seed = 7;
        const touched = new Map();
        const it = {
            w, h, cell, W: Math.ceil(w / cell), H: Math.ceil(h / cell),
            light: document.documentElement.dataset.theme === 'light' || document.body.dataset.theme === 'light',
            calm: matchMedia('(prefers-reduced-motion: reduce)').matches && !GiftShow.byHand,  // Then only `still` is drawn.
            layer, layers, rgb, mix, canvas, context, trim, tinted, smooth, ease, clamp, lerp,
            span: (t, from, to) => clamp((t - from) / (to - from)),  // How far t is from one time to another
            dither: (x, y) => BAYER[(y & 3) * 4 + (x & 3)],          // Draw a cell if its share is above this.
            random: () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; },
            // Parts of the real page. Style them with stage.set(), which the engine takes back at the end.
            dom: {popUp, box, page: document.querySelector('.app-container'), title: $('gift-title'), form: $('gift-form'), codes: [...document.querySelectorAll('#gift-code input')],
                status: $('gift-status'), present: $('present'), opened: $('gift-opened')},
            set(element, styles) {
                if (it.ended) return;
                if (!touched.has(element)) touched.set(element, element.getAttribute('style'));
                Object.assign(element.style, styles);
            },
            takeBack() {
                for (const [element, before] of touched) if (before === null) element.removeAttribute('style'); else element.setAttribute('style', before);
                touched.clear();
            },
            // Pictures: a Pokémon by its number, without its empty edge. null if there is none, so have a plan B.
            partOf,
            async sprite(number, {shiny = false, back = false} = {}) {
                if (document.body.classList.contains('ankimon-sprites-hidden')) return null;
                const image = await sprite(`../user_files/sprites/${back ? 'back' : 'front'}_default/${shiny ? 'shiny/' : ''}${number}.png`);
                return image && trim(image);
            },
            gift: null, mon: null, rest: null, art: null,
            state: {},  // For the show's own use
            words: () => reveal(false), land: () => reveal(true), done,
        };
        it.back = layer(false);
        it.front = layer(true);
        return it;
    }

    // Where the Pokémon, the present and the pop-up are in the end, in px of the window
    function measure() {
        const present = rectOf($('present')), box = rectOf(stage.dom.box);
        stage.box = box;
        stage.present = {x: present.x + 8, y: present.y + present.h - 5 - 66, w: 80, h: 66};
        stage.rim = present.y + present.h - 41;  // The Pokémon is hidden below this, by the front of the present.
        if (!stage.mon) return;
        const {w, h, size} = stage.mon;
        const feet = stage.mon.ball ? 36 : Math.min(37, 104 - h * size);
        stage.rest = {x: Math.round(present.x + 48 - w * size / 2), y: Math.round(present.y + 104 - feet - h * size), w: w * size, h: h * size};
    }

    async function choosePicture(gift) {
        const hidden = document.body.classList.contains('ankimon-sprites-hidden');
        const image = !hidden && gift.sprite ? await sprite(gift.sprite) : null;
        const cut = image && trim(image, gift.art?.slice(0, 4));
        const shown = cut || trim(await partOf('.ball', 36, 36).then(ball => { const c = canvas(36, 36); context(c).drawImage(ball, 0, 0, 36, 36); return c; }));
        stage.mon = {image: shown, w: shown.width, h: shown.height, size: cut ? 96 / Math.max(image.width, image.height) : 1, ball: !cut};
    }

    // ---- The course of a show ----
    let run = null;  // {phase, began, count}

    async function begin() {
        const show = shows[chosen];
        if (!show) return;
        end();
        stage = makeStage(show);
        const mine = stage;
        run = {show, phase: 'load', count: 0, began: 0};
        await document.fonts.load('italic 17px "Pixel UI Book"');  // A note that wraps in another font moves the present.
        if (stage !== mine) return;
        stage.art = Object.fromEntries(await Promise.all(['inside', 'front', 'lid'].map(async part => [part, await partOf(`.${part}`)])));
        measure();
        await prepare(run);
        if (stage === mine && run?.phase === 'load') start('wait');
    }

    async function prepare(own) {
        try {
            await own.show.load?.(stage);
        } catch (error) {
            broken(error);
            own.show = {};  // The gift opens without it.
        }
        own.loaded = true;
    }

    // A broken show must never keep the gift away.
    const broken = error => console.error(`Gift show ${chosen}:`, error);

    function start(phase) {
        Object.assign(run, {phase, count: 0, began: performance.now()});
        if (phase === 'wait' && run.gift) ready();
        else if (!GiftShow.byHand && !stage.calm) play(run);
    }

    // One clock for each run. That of an earlier one must not go on in the next.
    function play(own) {
        if (own.plays) return;
        own.plays = true;
        requestAnimationFrame(function next(now) {
            own.plays = run === own && active();
            if (!own.plays) return;
            catchUp(now);
            requestAnimationFrame(next);
        });
    }

    const active = () => run && ['wait', 'open', 'rest'].includes(run.phase);
    const pace = () => (run.phase === 'rest' ? REST : TICK);

    function tick() {
        for (const {target, g} of stage.layers) { g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; g.clearRect(0, 0, target.width, target.height); }
        run.count += 1;
        try {
            run.show[run.phase]?.(stage, run.count * pace(), run.count);
            if (run?.phase === 'open' && run.count * TICK > 20000) done();  // None takes this long.
        } catch (error) {
            broken(error);
            if (run.phase === 'rest') run.phase = 'over';
            else if (run.phase === 'wait') run.show = {};
            else done();
        }
    }

    function catchUp(now) {
        const due = Math.floor((now - run.began) / pace());
        if (due - run.count > 8) run.began = now - (run.count + 1) * pace();  // The window was covered or slow.
        for (let left = Math.min(8, due - run.count); left > 0 && active(); left -= 1) tick();
    }

    // The gift is here, and its words are in the pop-up already.
    async function open(gift, finish) {
        if (!stage || !run) return finish();
        const mine = run;
        run.finish = finish;
        stage.gift = gift;
        await choosePicture(gift);
        if (run !== mine) return;
        run.gift = gift;
        measure();
        if (run.phase === 'wait') ready();
    }

    function ready() {
        if (stage.calm || !run.show.open) return done();
        stage.dom.popUp.dataset.step = 'show';
        start('open');
    }

    let [spoken, landed] = [false, false];
    function reveal(all) {
        if (!run) return;
        const {popUp} = stage.dom;
        if (!spoken) { spoken = true; popUp.classList.add('staged'); run.finish(); }
        if (all && !landed) { landed = true; popUp.classList.add('landed'); }
    }

    // The end of a show, also when the player skips it. Its place stays behind the pop-up, and lives on.
    function done() {
        if (!run?.finish || !run.loaded || ['rest', 'over'].includes(run.phase)) return;
        const {show} = run;
        reveal(true);
        run.phase = 'over';
        stage.takeBack();
        stage.layers.forEach(({target, g}, index) => { if (index) target.remove(); else { g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, target.width, target.height); } });
        try { show.still?.(stage); } catch (error) { broken(error); }
        stage.layers = stage.layers.slice(0, 1);
        if (show.rest && !stage.calm) start('rest');
    }

    // A show is made for one size of the window. In a new one, the end of it is made again.
    async function fit() {
        if (!run || (innerWidth === stage.w && innerHeight === stage.h)) return;
        if (run.finish && !(run.gift && run.loaded)) return void setTimeout(fit, 200);  // The gift waits for the show.
        if (!run.gift) return void begin();
        done();
        const {show, gift} = run, [old, mine] = [stage, makeStage(show)];
        old.ended = true;
        [stage, run] = [mine, {show, gift, phase: 'load', count: 0, began: 0, finish() {}}];
        Object.assign(stage, {gift, art: old.art});
        await choosePicture(gift);
        if (stage !== mine) return;
        measure();
        await prepare(run);
        if (stage !== mine) return;
        const own = new Set(mine.layers.map(({target}) => target));
        for (const target of mine.dom.popUp.querySelectorAll('.gift-layer')) if (!own.has(target)) target.remove();
        done();
    }
    let resized = 0;
    addEventListener('resize', () => {
        clearTimeout(resized);
        if (stage) resized = setTimeout(fit, 200);
    });

    // Everything back to how it was: a refused code, or the pop-up closes.
    function end() {
        if (!stage) return;
        stage.takeBack();
        stage.ended = true;
        stage.dom.popUp.querySelectorAll('.gift-layer').forEach(target => target.remove());
        stage.dom.popUp.classList.remove('staged', 'landed');
        [stage, run, spoken, landed] = [null, null, false, false];
    }

    return {
        shows, add: (name, show) => { shows[name] = show; },
        // The next show. Its script is only loaded now, as each is large. Resolves when it is there.
        choose(name) {
            chosen = name;
            if (!name || shows[name]) return null;
            return scripts[name] ??= new Promise(resolve => {
                document.head.append(Object.assign(document.createElement('script'), {
                    src: `gift_shows/${name}.js`, onload: resolve, onerror: resolve,
                }));
            });
        },
        begin, open, end,
        getFile: async path => path,  // gift.js asks Python.
        skip: () => { if (run?.gift) done(); },
        get running() { return Boolean(stage && run && !['rest', 'over'].includes(run.phase)); },
        get landed() { return landed; },  // The gift stands there. What follows is only the end of the party.
        get state() { return run && {phase: run.phase, count: run.count, ms: Math.round(run.count * pace()), spoken, landed}; },
        // Tests turn the clock themselves: up to `ms` of a phase, one picture after the other.
        byHand: false,
        turn(phase, ms) { while (active() && run.phase === phase && run.count * pace() < ms) tick(); return this.state; },
    };
})();
