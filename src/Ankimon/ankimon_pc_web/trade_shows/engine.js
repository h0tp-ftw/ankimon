// Plays the end of a trade over the whole window: the player's Pokémon goes on a journey, and
// the one of the partner comes. trade.js starts it. A show is one file in this folder:
//
//   TradeShow.add('name', {
//       title: 'What it is',
//       cell: 4,                    // Size of one pixel of its picture, in px of the window (3 or 4)
//       length: 5000,               // Until the new Pokémon stands at stage.home, in ms (4000 to 7000)
//       rate: 60,                   // Only if the camera or the whole picture moves. See below.
//       async load(stage) {},       // Get sprites and paint what stays the same. Runs once, before the first picture.
//       play(stage, t, n) {},       // Every picture. t = ms since the start, up to `length`, n = its number.
//       still(stage) {},            // The last picture, which stays behind the words.
//       rest(stage, t, n) {},       // From then on, slowly and for as long as the window is open: it lives on.
//   });
//
// `still` must look like the last picture of `play` and the first of `rest`. In both, the engine shows
// the new Pokémon itself, moving, with its feet at stage.home, so they don't draw it. The words stand
// at the foot of the window, below stage.foot. A click or a key skips to the end.
// There are 24 pictures a second, 12 in `rest`, and every one is drawn, in order, so a show may keep
// state from one to the next (stage.state). Every layer is empty at the start of each picture.
// With `rate: 60` a moving world glides. A slow computer leaves some of those pictures out, so what
// they show may only depend on t, and never on n or on how many there were before.
//
// It has to work with Pokémon of any size and color, without sprites, in light mode, and from
// 420x590 to 1920x1080. No part of the window may flash more than three times a second.
// `load` and `still` run again when the window gets another size after the end.
window.TradeShow = (() => {
    'use strict';
    const REST = 1000 / 12;
    const shows = {}, scripts = {};
    let stage = null, run = null;

    const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
    const lerp = (from, to, k) => from + (to - from) * k;
    const canvas = (width, height) => Object.assign(document.createElement('canvas'), {width: Math.max(1, Math.ceil(width)), height: Math.max(1, Math.ceil(height))});
    const context = (target) => Object.assign(target.getContext('2d'), {imageSmoothingEnabled: false});
    const ease = {
        in: (k) => k * k, out: (k) => 1 - (1 - k) ** 2, inOut: (k) => (k < 0.5 ? 2 * k * k : 1 - 2 * (1 - k) ** 2),
        in3: (k) => k ** 3, out3: (k) => 1 - (1 - k) ** 3, inOut3: (k) => (k < 0.5 ? 4 * k ** 3 : 1 - 4 * (1 - k) ** 3),
        back: (k) => 1 + 2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2,
        bounce: (k) => (k < 0.3636 ? 7.5625 * k * k : k < 0.7273 ? 7.5625 * (k -= 0.5455) * k + 0.75 : k < 0.9091 ? 7.5625 * (k -= 0.8182) * k + 0.9375 : 7.5625 * (k -= 0.9545) * k + 0.984),
    };
    const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((n) => (n + 0.5) / 16);

    // ---------------- The Poké Ball ----------------
    // 11 by 11 pixels, at any angle. The light on it stays where the light comes from. It has
    // these colors in both themes, like the icon of the window.
    const PAINT = {line: '#10161d', top: '#e8443c', light: '#ff9a8f', bottom: '#f6f8fa'};

    function drawBall(canvas, degrees = 0) {
        const pen = canvas.getContext('2d');
        const [cos, sin] = [Math.cos((degrees * Math.PI) / 180), Math.sin((degrees * Math.PI) / 180)];
        pen.clearRect(0, 0, 11, 11);
        for (let y = -5; y <= 5; y += 1) {
            for (let x = -5; x <= 5; x += 1) {
                const far = Math.hypot(x, y);
                if (far >= 5.7) continue;
                const [across, down] = [Math.abs(x * cos + y * sin), y * cos - x * sin];
                const middle = Math.abs(down);
                let part = down < 0 ? 'top' : 'bottom';
                if (part === 'top' && ((y === -3 && (x === -2 || x === -1)) || (y === -2 && x === -3))) part = 'light';
                if (middle < 0.5 || (across < 1.6 && middle < 1.5)) part = 'line';
                if (across < 1.6 && middle < 0.5) part = 'bottom';  // The button
                if (far > 4.6) part = 'line';
                pen.fillStyle = PAINT[part];
                pen.fillRect(x + 5, y + 5, 1, 1);
            }
        }
        return canvas;
    }

    // null if there is none. A show must not wait for a picture forever.
    const picture = (src) => new Promise((resolve) => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = () => resolve(null);
        setTimeout(resolve, 2000, null);
        if (src) image.src = src; else resolve(null);
    });

    // The part of a picture that isn't empty, on a canvas of its own
    function trim(image) {
        const whole = canvas(image.width, image.height), g = whole.getContext('2d', {willReadFrequently: true});
        g.drawImage(image, 0, 0);
        const {data} = g.getImageData(0, 0, whole.width, whole.height);
        let [left, top, right, bottom] = [whole.width, whole.height, 0, 0];
        for (let i = 3; i < data.length; i += 4) if (data[i] > 20) {
            const x = (i >> 2) % whole.width, y = Math.floor((i >> 2) / whole.width);
            [left, top, right, bottom] = [Math.min(left, x), Math.min(top, y), Math.max(right, x + 1), Math.max(bottom, y + 1)];
        }
        if (right <= left) return null;
        const cut = canvas(right - left, bottom - top);
        context(cut).drawImage(whole, -left, -top);
        return cut;
    }

    // The bytes of a canvas that is finished. Reading one is slow, so it is read only once. Don't change them.
    const read = new WeakMap();
    const pixels = (target) => {
        if (!read.has(target)) read.set(target, target.getContext('2d').getImageData(0, 0, target.width, target.height).data);
        return read.get(target);
    };

    // The same shape in one color, or mixed with it
    function tinted(image, color, amount = 1) {
        const copy = canvas(image.width, image.height), g = context(copy);
        g.drawImage(image, 0, 0);
        g.globalCompositeOperation = 'source-atop';
        g.globalAlpha = amount;
        g.fillStyle = color;
        g.fillRect(0, 0, copy.width, copy.height);
        return copy;
    }

    async function makeStage(show, {view, popUp, sprite, typeColor}) {
        const cell = show.cell || 4;
        const [w, h] = [innerWidth, innerHeight];
        const layers = [];
        const layer = (size, order) => {
            const target = canvas(w / size, h / size);
            target.className = 'trade-layer';
            target.setAttribute('aria-hidden', 'true');
            target.style.cssText = `width: ${target.width * size}px; height: ${target.height * size}px; z-index: ${order}`;
            popUp.append(target);
            const g = context(target);
            layers.push({target, g});
            return g;
        };
        const style = getComputedStyle(document.body);
        const probe = canvas(1, 1).getContext('2d', {willReadFrequently: true});
        const rgb = (color) => {  // '#rrggbb', 'type-fire', 'bg-dark', 'white', ...  as [r, g, b]
            if (Array.isArray(color)) return color;
            probe.clearRect(0, 0, 1, 1);
            probe.fillStyle = style.getPropertyValue(`--${color}`).trim() || color;
            probe.fillRect(0, 0, 1, 1);
            return [...probe.getImageData(0, 0, 1, 1).data].slice(0, 3);
        };
        const mix = (one, two, k) => {  // k = 0 is `one`
            const [a, b] = [rgb(one), rgb(two)];
            return `rgb(${a.map((part, i) => Math.round(lerp(part, b[i], k))).join()})`;
        };
        const balls = new Map();
        const ballAt = (degrees) => {
            const step = ((Math.round(degrees / 15) * 15) % 360 + 360) % 360;
            if (!balls.has(step)) balls.set(step, drawBall(canvas(11, 11), step));
            return balls.get(step);
        };
        async function guest(mon) {
            const image = document.body.classList.contains('ankimon-sprites-hidden') ? null : await picture(mon.picture);
            // Without a sprite, a large Poké Ball stands for it.
            const large = canvas(44, 44);
            context(large).drawImage(ballAt(0), 0, 0, 44, 44);
            const art = (image && trim(image)) || large;
            const colors = mon.types.map(({t}) => mix(typeColor(t).slice(4, -1).replace('--', ''), 'black', 0));
            // As in trade.js: twice as large, if there is room for that at the end
            const largest = Math.min(292 / art.width, 264 / art.height);
            const unit = largest >= 2 ? 2 : Math.min(1, largest);
            return {
                name: mon.name, shiny: mon.shiny, types: mon.types.map(({t}) => t), art, isBall: art === large, unit,
                w: (art.width * unit) / cell, h: (art.height * unit) / cell,  // At its full size, in cells
                color: colors[0], color2: colors[1] || colors[0],
            };
        }
        const paints = new WeakMap();
        const painted = (art, color, amount) => {
            const key = `${color}/${Math.round(amount * 20)}`;
            if (!paints.has(art)) paints.set(art, new Map());
            const known = paints.get(art);
            if (!known.has(key)) known.set(key, tinted(art, color, Math.round(amount * 20) / 20));
            return known.get(key);
        };
        let seed = 7;
        const W = Math.ceil(w / cell), H = Math.ceil(h / cell);
        const foot = Math.floor((h - (w <= 535 ? 152 : 104)) / cell);
        const it = {
            w, h, cell, W, H, light: document.documentElement.dataset.theme === 'light',
            // Where the words begin, and where the new Pokémon stands in the end: the middle of its feet
            foot, home: {x: Math.round(W / 2), y: Math.min(Math.round(H * 0.79), foot - 3)},
            g: layer(cell, 1),      // The picture
            fine: layer(2, 2),      // Pokémon, whose pixels mostly have 2 px. stage.pokemon() draws here.
            front: layer(cell, 4),  // What is in front of them
            layers, rgb, mix, canvas, context, pixels, trim, tinted, ease, clamp, lerp,
            span: (t, from, to) => clamp((t - from) / (to - from)),  // How far t is from one time to another
            dither: (x, y) => BAYER[(y & 3) * 4 + (x & 3)],          // Draw a cell if its share is above this.
            random: () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; },
            state: {},  // For the show's own use
            // Another Pokémon for the scene by its number, as a canvas without its empty edge, or null.
            // Players can hide sprites, so have a plan B.
            async sprite(number) {
                if (document.body.classList.contains('ankimon-sprites-hidden')) return null;
                const image = await picture(await Promise.race([sprite(number), new Promise((resolve) => setTimeout(resolve, 2000))]));
                return image && trim(image);
            },
            // Draw stage.mine, stage.theirs or a sprite, with the middle of its feet at x, y (in cells).
            // `paint` is a color that covers it by `amount`: 'white' for a flash, '#000' for a shadow.
            // `on` is 'fine' or 'front'. `wide` and `high` stretch it, and `degrees` turns it around its middle.
            pokemon(mon, x, y, {scale = 1, flip = false, alpha = 1, paint = '', amount = 1, degrees = 0, wide = 1, high = 1, on = 'fine'} = {}) {
                const art = mon.art || mon;
                const image = paint ? painted(art, paint, amount) : art;
                const g = on === 'front' ? it.front : it.fine;
                const unit = (mon.unit || 2) / (on === 'front' ? cell : 2);  // A pixel of the sprite on this layer
                const at = on === 'front' ? 1 : cell / 2;
                const [width, height] = [art.width * unit * scale * wide, art.height * unit * scale * high];
                if (width < 0.5 || height < 0.5 || alpha <= 0) return;
                g.save();
                g.globalAlpha = alpha;
                g.translate(Math.round(x * at), Math.round(y * at - height / 2));
                if (degrees) g.rotate((degrees * Math.PI) / 180);
                if (flip) g.scale(-1, 1);
                g.drawImage(image, Math.round(-width / 2), Math.round(-height / 2), Math.round(width), Math.round(height));
                g.restore();
            },
            // A Poké Ball with its middle at x, y (in cells), 44 px wide. `open` lifts its lid, from 0 to 1.
            ball(x, y, {degrees = 0, scale = 1, open = 0, alpha = 1, g = it.g} = {}) {
                const image = ballAt(degrees), size = (44 / cell) * scale;
                const [left, top, half] = [Math.round(x - size / 2), Math.round(y - size / 2), Math.round(size / 2)];
                g.save();
                g.globalAlpha = alpha;
                if (!open) g.drawImage(image, left, top, Math.round(size), Math.round(size));
                else {
                    g.drawImage(image, 0, 5, 11, 6, left, top + half, Math.round(size), half);
                    g.drawImage(image, 0, 0, 11, 5, left, top - Math.round(open * half * 1.2), Math.round(size), half);
                }
                g.restore();
            },
            // One cell, or a block of them
            dot(x, y, color, width = 1, height = width, g = it.g) {
                g.fillStyle = color;
                g.fillRect(Math.round(x), Math.round(y), width, height);
            },
            // A picture of W by `height` cells whose colors go over into each other in dots, from top to bottom.
            // `stops` are [share from 0 to 1, color].
            sky(stops, height = H, width = W) {
                const target = canvas(width, height), pen = target.getContext('2d');
                const [colors, picture] = [stops.map(([at, color]) => [at, rgb(color)]), pen.createImageData(target.width, target.height)];
                for (let y = 0; y < target.height; y += 1) {
                    const at = y / Math.max(1, target.height - 1);
                    let i = 0;
                    while (i < colors.length - 2 && at > colors[i + 1][0]) i += 1;
                    const [[from, one], [to, two]] = [colors[i], colors[Math.min(i + 1, colors.length - 1)]];
                    const share = clamp((at - from) / Math.max(0.0001, to - from));
                    for (let x = 0; x < target.width; x += 1) {
                        const color = share > BAYER[(y & 3) * 4 + (x & 3)] ? two : one, n = (y * target.width + x) * 4;
                        picture.data.set([...color, 255], n);
                    }
                }
                pen.putImageData(picture, 0, 0);
                return target;
            },
        };
        it.mine = await guest(view.mine);
        it.theirs = await guest(view.theirs);
        return it;
    }

    // A broken show must never keep the Pokémon away: the trade is saved.
    const broken = (error) => console.error(`Trade show ${run?.name}:`, error);

    const empty = () => {
        for (const {target, g} of stage.layers) { g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; g.clearRect(0, 0, target.width, target.height); }
    };
    const active = () => run && (run.phase === 'play' || run.phase === 'rest');
    const pace = () => (run.phase === 'rest' ? REST : 1000 / (run.show.rate || 24));

    function tick() {
        run.count += 1;
        const t = run.count * pace();
        if (run.phase === 'play' && t >= (run.show.length || 5000)) return finish();
        try {
            empty();
            run.show[run.phase](stage, t, run.count);
        } catch (error) {
            broken(error);
            if (run.phase === 'rest') run.phase = 'over'; else finish();
        }
        return undefined;
    }

    function start(phase) {
        Object.assign(run, {phase, count: 0, began: performance.now()});
        if (!TradeShow.byHand) requestAnimationFrame(next);
    }
    let clock = 0;
    function next(now) {
        cancelAnimationFrame(clock);
        if (!active()) return;
        if (!run.popUp.open) return void end();
        const due = Math.floor((now - run.began) / pace());
        // Only the newest one, or a slow computer would never catch up with so many.
        if (run.phase === 'play' && run.show.rate > 24 && due - run.count <= 24) run.count = Math.max(run.count, due - 1);
        if (due - run.count > 8) run.began = now - (run.count + 1) * pace();  // The window was covered or slow.
        for (let left = Math.min(8, due - run.count); left > 0 && active(); left -= 1) tick();
        clock = requestAnimationFrame(next);
    }

    // The last picture, also for a player who skips there. It lives on behind the words.
    function finish() {
        if (!run || run.phase !== 'play') return;
        run.phase = 'over';
        settle();
        run.done(true);
        remake();
    }

    function settle() {
        empty();
        try { run.show.still?.(stage); } catch (error) { broken(error); }
        run.trade.land(stage.home.x * stage.cell, stage.home.y * stage.cell);
        if (run.show.rest) start('rest');
    }

    // In a window of another size, the last picture is made again. A show that plays ends first.
    const fits = () => stage.w === innerWidth && stage.h === innerHeight;
    async function remake() {
        const mine = run;
        if (!mine || mine.making || !['rest', 'over'].includes(mine.phase) || fits()) return;
        [mine.phase, mine.making] = ['over', true];
        const next = await makeStage(mine.show, mine.trade);
        let problem = null;
        try { await mine.show.load?.(next); } catch (error) { problem = error; }
        mine.making = false;
        const old = run === mine && !problem ? stage : next;
        old.layers.forEach(({target}) => target.remove());
        if (problem) broken(problem);
        if (old === next) return;
        stage = next;
        settle();
        remake();
    }
    let later = 0;
    addEventListener('resize', () => {
        clearTimeout(later);
        later = setTimeout(remake, 150);
    });

    function end() {
        stage?.layers.forEach(({target}) => target.remove());
        [stage, run] = [null, null];
    }

    return {
        shows, add: (name, show) => { shows[name] = show; }, end, drawBall,
        // The script of a show is only loaded when it plays. Resolves when it is there.
        fetch(name) {
            if (shows[name]) return Promise.resolve();
            return scripts[name] ??= new Promise((resolve) => {
                document.head.append(Object.assign(document.createElement('script'), {src: `${TradeShow.folder}${name}.js`, onload: resolve, onerror: resolve}));
            });
        },
        // Resolves with true at the last picture, or with false if there is no such show.
        async play(name, trade) {
            end();
            await TradeShow.fetch(name);
            const show = shows[name];
            if (!show) return false;
            stage = await makeStage(show, trade);
            const mine = stage;
            return new Promise((done) => {
                run = {name, show, trade, phase: 'load', count: 0, began: 0, popUp: trade.popUp, done};
                Promise.resolve().then(() => show.load?.(stage)).then(() => {
                    if (stage === mine) start('play');
                }, (error) => {
                    broken(error);
                    end();
                    done(false);
                });
            });
        },
        skip: finish,
        get playing() { return run?.phase === 'play' || run?.phase === 'load'; },
        get state() { return run && {name: run.name, phase: run.phase, count: run.count, ms: Math.round(run.count * pace())}; },
        folder: 'trade_shows/',
        // Tests turn the clock themselves: up to `ms` of a phase, one picture after the other.
        byHand: false,
        turn(phase, ms) { while (active() && run.phase === phase && (run.count + 1) * pace() <= ms) tick(); return TradeShow.state; },
    };
})();
