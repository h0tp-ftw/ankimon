// The pop-up for the Bottle Caps in the bag: the chart of the six stats, large, with the
// Pokémon in front of it and the caps below. A cap makes one stat as good as it can be, and
// a gold one all six.
//
//   const {open} = bottleCaps({popUp, el, setSprite, nameNodes, number, openPopUp, isStill, isSure, use, used});
//
// `open(mon)` shows the caps for a Pokémon. `isSure(cap, stat)` asks the player, without a
// stat about all six. `use(mon, item, stat)` uses one up, and answers as Python does. `used(mon, answer)` comes after the player has seen it. The shape starts
// around the Pokémon, so that the weakest corner can be seen, too. It says how perfect a stat
// is and not how high, so a number is only there for the stat under the cursor, and for one
// that has just become better.
(() => {
    'use strict';

    const CLOCKWISE = ['hp', 'atk', 'def', 'spe', 'spd', 'spa'];  // From the top, as in the games
    const ALL_SIX = 'all';
    const GOLD = 'gold-bottle-cap';
    const PERFECT = 31;

    const PIXEL = 2;             // A pixel of the chart is two of the page, like the lines and steps.
    const [WIDTH, HEIGHT] = [179, 207];
    const [X, Y] = [(WIDTH - 1) / 2, (HEIGHT - 1) / 2];
    const RADIUS = 74;
    const INNER = 0.62;          // Where an IV of 0 is, as a part of that
    const LARGE = 82;            // A Pokémon up to this size is twice as large as in its picture.
    const TICK = 33;             // One step of everything that moves, in milliseconds
    const FLIGHT = 8;            // In ticks, as the next two
    const COUNT = 8;
    const SPARK = 9;
    const PAUSE = 400;           // For the second half of a double click, in milliseconds

    const canImprove = ({stat}) => stat.iv < PERFECT;
    const wait = (ticks) => new Promise((done) => { setTimeout(done, ticks * TICK); });
    const onPixel = (value) => `${Math.round(value / PIXEL) * PIXEL}px`;

    function corner(i, share) {
        const angle = ((i * 60 - 90) * Math.PI) / 180;
        return [Math.round(X + RADIUS * share * Math.cos(angle)), Math.round(Y + RADIUS * share * Math.sin(angle))];
    }
    const outline = (shares) => shares.map((share, i) => corner(i, INNER + (1 - INNER) * share));
    // "Spezialverteidigung" has no space, and is twice as long as any other word.
    const breakable = (name) => name.replace(/^(\p{L}{6,})(angriff|verteidigung)$/u, '$1\u00ad$2');

    // ---------------- Pixels ----------------
    // Canvas would smooth every slanted line, so these set whole pixels.
    function line(pen, points, dash = 0) {
        let n = 0;
        points.forEach(([x, y], i) => {
            const [toX, toY] = points[(i + 1) % points.length];
            const length = Math.max(Math.abs(toX - x), Math.abs(toY - y));
            for (let at = 0; at < length; at++, n++) {
                if (dash && n % (2 * dash) >= dash) continue;
                pen.fillRect(Math.round(x + ((toX - x) * at) / length), Math.round(y + ((toY - y) * at) / length), 1, 1);
            }
        });
    }

    function fill(pen, points) {
        for (let y = 0; y < HEIGHT; y++) {
            const ends = [];
            points.forEach(([x, top], i) => {
                const [toX, bottom] = points[(i + 1) % points.length];
                if ((top <= y) !== (bottom <= y)) ends.push(Math.round(x + ((toX - x) * (y - top)) / (bottom - top)));
            });
            ends.sort((a, b) => a - b);
            for (let i = 0; i < ends.length; i += 2) pen.fillRect(ends[i], y, ends[i + 1] - ends[i], 1);
        }
    }

    window.bottleCaps = ({popUp, el, setSprite, nameNodes, number, openPopUp, isStill, isSure, use, used}) => {
        const close = popUp.querySelector('[data-close]');
        const place = popUp.querySelector('.cap-chart');
        const [canvas, portrait] = place.children;
        const pen = canvas.getContext('2d');
        Object.assign(canvas, {width: WIDTH, height: HEIGHT});

        let mon = null;
        let opened = 0;
        let caps = [];      // What was in the bag when it opened, with what is left: {item, n, count, place}
        let corners = [];   // {stat, button, dot, now, best, solid, reach, shown, step, next, turn}
        let aim = null;     // What the mouse or the keyboard is on: a stat or ALL_SIX
        let asked = null;   // What the player has to confirm
        let sent = null;    // What a cap is being used on
        let finish = null;  // What comes after the last step of that
        let sparks = [];
        let clock = null;

        const capFor = (pick) => caps.find(({item, count}) => count > 0 && (item === GOLD) === (pick === ALL_SIX));
        const canUse = (pick) => Boolean(capFor(pick)) && corners.some((one) => canImprove(one) && [ALL_SIX, one.stat.k].includes(pick));
        // Whether the chart shows what this stat will be
        const isAimed = (one) => canImprove(one) && [ALL_SIX, one.stat.k].includes(sent || asked || (canUse(aim) && aim));

        // ---------------- Drawing ----------------
        function draw() {
            const colors = getComputedStyle(place);
            const ink = (name, alpha = 1) => {
                pen.fillStyle = colors.getPropertyValue(name);
                pen.globalAlpha = alpha;
            };
            pen.clearRect(0, 0, WIDTH, HEIGHT);
            ink('--line');
            line(pen, outline(CLOCKWISE.map(() => 1)));
            const solid = outline(corners.map((one) => one.solid));
            if (corners.some((one) => one.reach > one.solid)) {
                const reach = outline(corners.map((one) => Math.max(one.reach, one.solid)));
                ink('--accent-blue', 0.16);
                fill(pen, reach);
                ink('--accent-blue');
                line(pen, reach, 2);
                // What the stats are already looks the same as before.
                pen.globalCompositeOperation = 'destination-out';
                fill(pen, solid);
                pen.globalCompositeOperation = 'source-over';
            }
            ink('--accent-blue', 0.35);
            fill(pen, solid);
            ink('--accent-blue');
            line(pen, solid);
            // A mark on every corner, which is filled when the stat is perfect
            corners.forEach((one, i) => {
                const [x, y] = corner(i, 1);
                ink(canImprove(one) ? '--line-hover' : '--text-bright');
                pen.fillRect(x - 2, y - 2, 5, 5);
                if (canImprove(one)) pen.clearRect(x - 1, y - 1, 3, 3);
            });
            for (const {x, y, dx, dy, age, name} of sparks) {
                ink(name);
                const size = Math.ceil((SPARK - age) / 3);
                pen.fillRect(Math.round(x + dx * age - size / 2), Math.round(y + dy * age - size / 2), size, size);
            }
        }

        function paint() {
            for (const one of corners) {
                const {stat, button, now, shown} = one;
                const isOpen = canUse(stat.k);
                now.textContent = number(shown);
                button.classList.toggle('aimed', isAimed(one));
                button.classList.toggle('told', isAimed(one) || Boolean(one.isBetter));
                button.disabled = !isOpen;
                one.dot.hidden = !isOpen;
                button.setAttribute('aria-label', `${stat.n} ${stat.value}${isOpen ? `, ${stat.best} with a ${capFor(stat.k).n}` : ''}`);
            }
            for (const {item, n, count, place: part} of caps) {
                const isOpen = item === GOLD ? canUse(ALL_SIX) : corners.some(({stat}) => canUse(stat.k));
                part.lastElementChild.textContent = `×${count}`;
                part.classList.toggle('none', !isOpen);
                if (item !== GOLD) continue;
                part.disabled = !isOpen;
                part.setAttribute('aria-label', `All six with a ${n}. You have ${count}.`);
            }
            draw();
        }

        // One step of everything that moves, until nothing does
        function tick() {
            const still = isStill();
            let moving = false;
            const move = (one, key, goal, by) => {
                const before = one[key];
                one[key] = still ? goal : before < goal ? Math.min(goal, before + by) : Math.max(goal, before - by);
                moving = moving || one[key] !== before;
            };
            for (const one of corners) {
                if (one.turn > 0) {
                    one.turn -= 1;
                    moving = true;
                    if (one.turn && !still) continue;
                    Object.assign(one, {turn: 0, stat: one.next, isBetter: true});
                    burst(one);
                }
                move(one, 'solid', one.stat.iv / PERFECT, 0.34);
                move(one, 'reach', isAimed(one) ? 1 : one.stat.iv / PERFECT, 0.2);
                move(one, 'shown', one.stat.value, one.step);
            }
            sparks = still ? [] : sparks.map((spark) => ({...spark, age: spark.age + 1})).filter(({age}) => age < SPARK);
            paint();
            if (moving || sparks.length) return;
            clearInterval(clock);
            clock = null;
            finish?.();
        }

        function play() {
            clock = clock || setInterval(tick, TICK);
            tick();
        }

        // Loose pixels from a corner that just became perfect
        function burst(one) {
            const [x, y] = corner(corners.indexOf(one), 1);
            for (let n = 0; n < 12; n++) {
                const angle = ((n * 30 + 15) * Math.PI) / 180;
                const speed = [2.6, 1.5][n % 2];
                sparks.push({x, y, dx: Math.cos(angle) * speed, dy: Math.sin(angle) * speed, age: 1, name: ['--text-bright', '--accent-blue'][n % 2]});
            }
        }

        // ---------------- Using a cap ----------------
        const pickOf = (part) => part.closest('[data-stat]')?.dataset.stat || null;

        function pointAt(pick) {
            if (!mon || pick === aim) return;
            aim = pick;
            play();
        }

        // From right above its place in the row, in an arc
        async function fly(picture, [x, y]) {
            if (isStill() || !picture.getClientRects().length) return;
            const [from, box] = [picture.getBoundingClientRect(), place.getBoundingClientRect()];
            const cap = el('img', {class: 'cap-flying', alt: '', src: picture.getAttribute('src')});
            const [startX, startY] = [from.left + from.width / 2 - box.left, from.top - from.height / 2 - box.top];
            place.append(cap);
            const frames = Array.from({length: FLIGHT + 1}, (_, i) => {
                const way = i / FLIGHT;
                const at = [startX + (x - startX) * way, startY + (y - startY) * way - 30 * Math.sin(Math.PI * way)];
                return {transform: `translate(${at.map(onPixel)})`, easing: 'step-end'};
            });
            cap.animate(frames, {duration: FLIGHT * TICK, fill: 'both'});
            await wait(FLIGHT);
            cap.remove();
        }

        // The Pokémon hops. Under a gold cap, all of it also lights up twice.
        function hop(isGold) {
            if (isStill()) return;
            const jump = [0, 0.7, 1, 1, 0.7, 0, 0.3, 0].map((share) => ({transform: `translateY(${onPixel(-share * (isGold ? 24 : 14))})`, easing: 'step-end'}));
            portrait.animate(jump, 360);
            if (!isGold) return;
            const light = 'brightness(0) invert(1)';
            portrait.animate([light, 'none', light, 'none'].map((filter) => ({filter, easing: 'step-end'})), 280);
        }

        async function spend(pick) {
            if (sent || asked || !canUse(pick)) return;
            const about = mon;
            const cap = capFor(pick);
            asked = pick;
            play();
            const sure = await isSure(cap, corners.find(({stat}) => stat.k === pick)?.stat);
            asked = null;
            if (mon !== about) return;
            if (!sure) return void play();
            const isGold = pick === ALL_SIX;
            sent = pick;
            cap.count -= 1;
            play();
            const end = isGold ? [X, Y] : corner(CLOCKWISE.indexOf(pick), 1);
            const [answer] = await Promise.all([
                use(about, cap.item, isGold ? '' : pick), fly(cap.place.querySelector('img'), end.map((value) => value * PIXEL)),
            ]);
            if (mon !== about || !answer?.ok) {
                if (mon === about) popUp.close();
                used(about, answer);
                return;
            }
            finish = () => {
                [finish, sent] = [null, null];
                used(about, answer);
                if (!mon) return;  // It closed before the end.
                mon = answer.details;
                // It can have gained a level in the meantime.
                for (const one of corners) show(one, mon.stats.find(({k}) => k === one.stat.k));
                paintPortrait();
                for (const one of caps) one.count = mon.caps.find(({item}) => item === one.item)?.count || 0;
                close.focus();  // So that one more Enter never uses one more cap
                play();
            };
            let turn = 1;
            for (const one of corners) {
                one.next = answer.details.stats.find(({k}) => k === one.stat.k);
                if (one.next.iv === one.stat.iv) continue;
                one.step = Math.max(1, Math.ceil((one.next.value - one.stat.value) / COUNT));
                one.turn = turn;
                turn += 2;  // One after the other
            }
            popUp.querySelector('[role="status"]').textContent = corners.filter((one) => one.turn).map(({next}) => `${next.n} ${next.value}`).join(', ');
            hop(isGold);
            play();
        }

        // ---------------- The pop-up ----------------
        function buildCorner(id, i) {
            const stat = mon.stats.find(({k}) => k === id);
            const [now, best] = [el('span'), el('span', {text: number(stat.best)})];
            const button = el('button', {class: 'cap-corner px-tile', 'data-stat': id}, breakable(stat.n),
                el('b', {}, now, el('i', {class: 'px-arrow solid'}), best));
            const [x, y] = corner(i, 1);
            // Clear of the lines, which are slanted at the sides
            const away = (x === X ? 5 : 14) * Math.sign(y - Y);
            // The mark on the line does the same as the name.
            const dot = el('span', {class: 'cap-dot', 'data-stat': id});
            dot.style.top = `${(y + 0.5) * PIXEL}px`;
            dot.addEventListener('click', () => button.focus());
            dot.style.left = button.style.left = `${(x + 0.5) * PIXEL}px`;
            button.style.top = `${(y + 0.5 + away) * PIXEL}px`;
            button.classList.toggle('above', y < Y);
            const share = stat.iv / PERFECT;
            return {stat, button, dot, now, best, solid: share, reach: share, shown: stat.value, step: 1, next: stat, turn: 0};
        }

        function show(one, stat) {
            one.stat = stat;
            one.best.textContent = number(stat.best);
        }

        // The gold one is a button, because it goes to no corner.
        function buildCap(cap) {
            const picture = el('img', {alt: ''});
            setSprite(picture, cap.sprite);
            const isGold = cap.item === GOLD;
            const words = [picture, el('span', {text: cap.n}), el('b')];
            return {...cap, place: isGold ? el('button', {class: 'px-button', 'data-stat': ALL_SIX}, ...words) : el('p', {}, ...words)};
        }

        // Twice as large if it fits, so that its pixels stay square. Its middle is what can be seen.
        function paintPortrait() {
            const [x, y, w, h, width, height] = mon.art || [0, 0, 96, 96, 96, 96];
            const size = Math.max(w, h) <= LARGE ? 2 : 1;
            setSprite(portrait, mon.sprite);
            Object.assign(portrait.style, {
                width: `${width * size}px`,
                height: `${height * size}px`,
                left: `calc(50% - ${Math.round((x + w / 2) * size)}px)`,
                top: `calc(50% - ${Math.round((y + h / 2) * size)}px)`,
            });
        }

        function open(details) {
            mon = details;
            opened = performance.now();
            [aim, asked, sent, sparks] = [null, null, null, []];
            popUp.querySelector('[role="status"]').textContent = '';
            // A long name without a space starts on the same line.
            popUp.querySelector('h3').replaceChildren('Train\u00a0', ...nameNodes(mon.name, mon.shiny, mon.gift));
            caps = mon.caps.map(buildCap);
            popUp.querySelector('.caps').replaceChildren(...caps.map((cap) => cap.place));
            corners = CLOCKWISE.map(buildCorner);
            place.replaceChildren(canvas, portrait, ...corners.flatMap(({dot, button}) => [dot, button]));
            paintPortrait();
            paint();
            openPopUp(popUp, close);
        }

        // ---------------- Wiring ----------------
        popUp.addEventListener('click', (event) => {
            if (performance.now() - opened < PAUSE) event.stopImmediatePropagation();
        }, true);
        popUp.addEventListener('click', ({target}) => spend(pickOf(target)));
        popUp.addEventListener('pointermove', ({target}) => pointAt(pickOf(target)));
        popUp.addEventListener('pointerleave', () => pointAt(null));
        popUp.addEventListener('focusin', ({target}) => {
            if (!document.documentElement.hasAttribute('data-mouse')) pointAt(pickOf(target));
        });
        // "Match Anki" can change the colors at any time.
        new MutationObserver(() => { if (mon) draw(); }).observe(document.documentElement, {attributeFilter: ['data-theme']});
        popUp.addEventListener('close', () => {
            mon = null;
            clearInterval(clock);
            clock = null;
            finish?.();
        });

        return {open};
    };
})();
