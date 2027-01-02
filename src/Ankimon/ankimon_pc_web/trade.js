// A trade with another player, in a pop-up of the Pokémon PC.
//
//   const trade = tradeWindow({popUp, el, icon, nameNodes, setSprite, typeColor, number, call, openPopUp, swapped, finished});
//   trade.open(id)
//
// `swapped` hears the id of the new Pokémon as soon as it is saved. `finished` hears when the
// pop-up closes: the answer to a trade that was saved, and whether the player has seen the end.
//
// Two players swap a code, and then a password that both codes make together. The player
// copies and pastes, and never has to read either. trade_data.py decides everything: which
// Pokémon a code is, whether a password fits, and which trade the last button agrees to.
//
// Names come from saves and from other players, so everything is built from DOM nodes.
(() => {
    'use strict';

    const GENDERS = {M: 'Male', F: 'Female'};
    const WAIT = 700;    // Long enough to read "Copied" before the next step takes its place
    const CAREFUL = 400; // A second click on the last button is not a yes to the next one.

    const {drawBall} = window.TradeShow;

    // One pixel to a side with each tilt, as when something in it wants to get out
    const ROCKING = [[-14, 0], [-28, -4], [-28, -4], [-14, 0], [0, 0], [14, 0], [28, 4], [28, 4], [14, 0], [0, 0]];
    function tilt(canvas, [degrees, aside]) {
        drawBall(canvas, degrees);
        canvas.style.transform = aside ? `translateX(${aside}px)` : '';
    }

    // The endings in trade_shows take turns, and a player's first trade always ends with the
    // seasons. Two that look alike, or tell the same story, are never next to each other.
    const ENDINGS = [
        'seasons', 'first-trade', 'balloons', 'every-pixel', 'long-way', 'eclipse', 'storybook',
        'deep-sea', 'big-wheel', 'reflection', 'trains', 'two-worlds', 'bridge', 'melody',
        'shadow-play', 'constellation', 'paper-plane', 'ferry', 'clock', 'sky', 'lanterns',
    ];

    const wait = (time) => new Promise((done) => setTimeout(done, time));

    window.tradeWindow = ({popUp, el, icon, nameNodes, setSprite, typeColor, number, call, openPopUp, swapped, finished}) => {
        const box = popUp.firstElementChild;
        let now = null;  // The open trade: {view, at, fault, copied, busy, done, sides, asked}

        const ball = (name = 'trade-ball') => drawBall(el('canvas', {class: name, width: '11', height: '11', 'aria-hidden': 'true'}));
        const isStill = () => document.body.classList.contains('still') || matchMedia('(prefers-reduced-motion: reduce)').matches;

        // The foil of a name goes on where it was when the page is drawn again, so its glint
        // comes as often as elsewhere, and all names here have it at the same time.
        function named(mon) {
            const nodes = nameNodes(mon.name, mon.shiny, mon.gift);
            for (const node of nodes) if (node.style) node.style.animationDelay = `-${Math.round(performance.now())}ms`;
            return nodes;
        }

        // ---------------- Steps ----------------
        // `at` is where the player went back to. Without it, what they have decides.
        function step() {
            const {view, at, done} = now;
            if (done) return 'done';
            if (at) return at;
            // After the trade, nobody can copy the own password for the partner any more.
            if (view.their_password && view.password_sent) return 'ask';
            return view.theirs && view.sent ? 'passwords' : 'codes';
        }

        async function open(id) {
            const view = await call('openTrade', id);
            if (!view.ok) return view;
            now = {view, at: null, fault: view.fault, copied: '', busy: false, done: null, asked: 0};
            now.sides = {mine: spotFor('mine'), theirs: spotFor('theirs'), arrived: spotFor('arrived'), landed: spotFor('trade-landed')};
            box.className = 'px-box';
            delete box.dataset.step;  // Or the last button would not notice that the question is new.
            box.replaceChildren();
            paint();
            openPopUp(popUp, box.querySelector('[data-first]') || box.querySelector('button'));
            place();
            return view;
        }

        // One request at a time. What it is about can be closed by the time it is answered.
        async function ask(method, ...args) {
            const trade = now;
            if (!trade || trade.busy) return null;
            trade.busy = true;
            const answer = await call(method, trade.view.id, ...args);
            trade.busy = false;
            return trade === now ? answer : null;
        }

        async function copy(what) {
            const answer = await ask('copyForTrade', what);
            if (!answer) return;
            if (!answer.ok) return void say(answer.message);
            Object.assign(now, {fault: '', copied: what});
            paint();
            const trade = now;
            await wait(WAIT);
            if (trade !== now || now.copied !== what) return;
            now.view[what === 'code' ? 'sent' : 'password_sent'] = true;
            if (now.view[what === 'code' ? 'theirs' : 'their_password']) now.at = null;
            now.copied = '';
            paint();
        }

        // An empty text means the clipboard, which only Python reads.
        async function paste(text = '') {
            if (['ask', 'done'].includes(step())) return;
            const answer = await ask('pasteForTrade', text);
            if (!answer) return;
            if (!answer.ok) return void say(answer.message || 'That could not be read.');
            Object.assign(now, {view: answer, at: null, fault: answer.fault, copied: ''});
            paint();
        }

        async function renew() {
            const answer = await ask('renewTrade');
            if (!answer) return;
            if (!answer.ok) return void say(answer.message);
            Object.assign(now, {view: answer, at: null, fault: '', copied: ''});
            paint();
        }

        async function swap() {
            const trade = now;
            if (trade.busy || performance.now() - trade.asked < CAREFUL) return;
            trade.busy = true;
            // The pop-up can be closed before the answer comes. The trade is saved all the same.
            trade.swapping = call('finishTrade', trade.view.id, trade.view.offer).then((answer) => {
                trade.busy = false;
                if (answer.ok) {
                    trade.answer = answer;
                    swapped(answer.new);
                }
                return answer;
            });
            const answer = await trade.swapping;
            if (trade !== now) return;
            if (!answer.ok) {
                // What the question is about can have changed, so it is a new one.
                const view = await ask('openTrade');
                if (trade !== now) return;
                if (view?.ok) trade.view = view;
                trade.asked = performance.now();
                say(answer.message);
                return;
            }
            try {
                if (!isStill()) await celebrate(trade, answer.turn);
            } catch (error) {
                console.error(error);  // The trade is saved, whatever happens to its picture.
            }
            box.classList.remove('playing');
            trade.done = answer;
            if (trade === now) paint();
        }

        function goBack() {
            Object.assign(now, {at: step() === 'ask' ? 'passwords' : 'codes', fault: '', copied: ''});
            paint();
        }

        function goOn() {
            Object.assign(now, {at: null, fault: '', copied: ''});
            paint();
        }

        function say(fault) {
            now.fault = fault || 'Something went wrong.';
            paint();
        }

        // ---------------- Words ----------------
        // The title is what to do next, as in the AnkiSync windows.
        function title() {
            const {mine, theirs, leaves} = now.view;
            return {
                codes: () => ['Swap codes with your partner'],
                passwords: () => ['Now swap passwords'],
                ask: () => ['Trade ', ...named({...mine, name: leaves.name}), ' away for good?'],
                done: () => [...named(theirs), ' is yours now'],
            }[step()]();
        }

        // One line about this step, or none
        function detail() {
            const {view, done} = now;
            const {mine, leaves} = view;
            const what = step();
            if (what === 'done') return done.returned;
            if (what === 'codes' && view.old) return 'Your partner has an older Ankimon, so send them this code.';
            if (!view.grown) return '';
            // The partner gets it as it was when the code was copied. A Bottle Cap or a new move
            // changes neither the name nor the level, so there the two would look the same.
            const looksTheSame = leaves.name === mine.name && leaves.level === mine.level;
            if (what !== 'ask' || looksTheSame) return `Your partner gets ${mine.name} as it was when you copied the code.`;
            return `You give away ${leaves.name} at Lv ${leaves.level}, and your partner gets ${mine.name} at Lv ${mine.level}.`;
        }

        // Under a Pokémon, what its new owner has to know. A trainer level is no Pokémon's level.
        function lockLine(side) {
            const {mine, theirs, trainer} = now.view;
            if (side === 'mine') return mine.lock ? `Your partner needs trainer level ${mine.lock} to use it.` : '';
            return theirs?.lock ? `You need trainer level ${theirs.lock} to use it. You are at ${trainer}.` : '';
        }

        // Only under the new one: whoever gives a Pokémon away knows what they trained.
        function trainedLine(side) {
            const count = side === 'theirs' && now.view.theirs?.trained;
            if (!count) return '';
            return count > 1 ? `It keeps the ${count} stats that Bottle Caps trained.` : 'It keeps the stat that a Bottle Cap trained.';
        }

        // One line is always there, so nothing jumps: what went wrong, what to know, or what the
        // player keeps. Only a question about a Pokémon that has changed can need more.
        function lines() {
            const asks = step() === 'ask';
            const item = asks && !now.fault && heldItem();
            const words = now.fault && !asks ? '' : detail();
            const say = el('p', {class: 'trade-say', role: 'status'}, now.fault && el('span', {class: 'fault', text: now.fault}), now.fault && words && ' ', words);
            return item ? [item, words && say].filter(Boolean) : [say];
        }

        // What the own Pokémon holds is not part of the trade.
        function heldItem() {
            const {held} = now.view;
            if (!held) return null;
            const image = el('img', {alt: '', draggable: 'false'});
            setSprite(image, held.sprite);
            return el('p', {class: 'trade-say trade-item'}, image, 'You keep ', el('b', {text: held.n}));
        }

        // ---------------- Buttons ----------------
        function button(text, act, {primary, first, key} = {}) {
            const node = el('button', {class: `px-button${primary ? ' primary' : ''}`, type: 'button', text, 'data-key': key});
            if (first) node.dataset.first = 'true';
            node.addEventListener('click', act);
            return node;
        }

        function link(text, act, key) {
            const node = el('button', {class: 'px-link', type: 'button', text, 'data-key': key});
            node.addEventListener('click', act);
            return node;
        }

        // The left one is about the own Pokémon, and the right one about that of the partner.
        function actions() {
            const {view, copied} = now;
            const what = step();
            if (what === 'ask') return [button('Cancel', () => popUp.close()), button('Trade', swap, {primary: true, first: true})];
            const kind = what === 'codes' ? 'code' : 'password';
            const [given, got] = kind === 'code' ? [view.sent, view.theirs] : [view.password_sent, view.their_password];
            // Blue is what comes next.
            return [
                button(copied === kind ? 'Copied' : `Copy your ${kind}`, () => copy(kind), {primary: !given, first: !given, key: `copy-${kind}`}),
                button(`Paste their ${kind}`, () => paste(), {primary: given && !got, first: given && !got, key: `paste-${kind}`}),
            ];
        }

        // Only for a player who went back, or whose Pokémon has grown since the last code
        function otherWays() {
            const {view, at} = now;
            const what = step();
            const links = [
                what === 'codes' && (at || (view.grown && !view.theirs)) && link(at ? 'Start over' : 'Make a new code', renew),
                at && link('Go on', goOn),
            ].filter(Boolean);
            return links.length ? el('p', {class: 'trade-ways'}, ...links) : null;
        }

        // ---------------- Pokémon ----------------
        // Whole sizes keep the pixels square. The Pokémon stands on the ground, wherever it
        // is in its picture, and one that is too large is made to fit.
        function stand(spot, mon) {
            const image = spot.querySelector('img');
            const {naturalWidth: width, naturalHeight: height} = image;
            const [wide, high] = [spot.clientWidth, spot.clientHeight];
            if (!width || !high || !mon) return;
            // An animation needs all of its place: `art` is only from its first picture.
            const isMoving = /\.gif$/.test(mon.sprite || '') && !spot.matches('.trade-landed');
            const [x, y, w, h] = (!isMoving && mon.art) || [0, 0, width, height];
            const largest = Math.min((wide - 8) / w, high / h);
            // Side by side, both have the size of their pictures, or a Mew is as tall as a Charizard.
            const scale = largest >= 2 && spot.matches('.arrived, .trade-landed') ? 2 : Math.min(1, largest);
            const lift = spot.matches('.trade-landed') ? 0 : 12;
            const feet = Math.min(lift, high - h * scale);
            image.style.width = `${width * scale}px`;
            image.style.left = `${Math.round(wide / 2 - (x + w / 2) * scale)}px`;
            image.style.bottom = `${Math.round(feet - (height - y - h) * scale)}px`;
            image.style.imageRendering = scale < 1 ? 'auto' : '';
        }

        // They stay for the whole trade, so that no picture starts over.
        function spotFor(side) {
            const image = el('img', {alt: '', draggable: 'false', decoding: 'sync'});
            const spot = el('div', {class: `trade-spot unknown ${side}`}, ball(), image);
            image.addEventListener('load', () => stand(spot, spot.mon));
            return spot;
        }

        function show(spot, mon, opens) {
            if (spot.mon === mon) return stand(spot, mon);
            const was = spot.mon;
            spot.mon = mon;
            if (mon) setSprite(spot.querySelector('img'), mon.sprite);
            if (mon && !was && opens && !isStill()) return void openBall(spot, mon);
            reveal(spot, mon);
            return undefined;
        }

        function reveal(spot, mon) {
            spot.classList.toggle('unknown', !mon);
            spot.style.setProperty('--ground', mon ? typeColor(mon.types[0]?.t) : 'var(--line)');
            stand(spot, mon);
        }

        // The ball shakes, bursts, and there it is. Its name comes with it.
        async function openBall(spot, mon) {
            const canvas = spot.querySelector('.trade-ball');
            spot.classList.add('opening');
            for (const frame of [...ROCKING, ...ROCKING]) {
                tilt(canvas, frame);
                await wait(26);
            }
            tilt(canvas, [0, 0]);
            spot.classList.remove('opening');
            if (spot.mon !== mon) return;
            reveal(spot, mon);
            spot.classList.add('arrives');
            burst(spot, mon);
            await wait(450);
            spot.classList.remove('arrives');
        }

        // Light that flies out of the ball in pixels, gold for a shiny Pokémon
        async function burst(spot, mon) {
            const size = 64;
            const canvas = el('canvas', {class: 'trade-burst', width: String(size), height: String(size), 'aria-hidden': 'true'});
            const pen = canvas.getContext('2d');
            spot.append(canvas);
            pen.fillStyle = getComputedStyle(spot).getPropertyValue(mon.shiny ? '--shiny' : '--text-bright');
            for (let frame = 0; frame < 10; frame += 1) {
                pen.clearRect(0, 0, size, size);
                for (let i = 0; i < 16; i += 1) {
                    const angle = (i / 16) * Math.PI * 2;
                    const far = 7 + frame * (i % 2 ? 2.4 : 1.7);
                    const thick = frame < 5 && !(i % 2) ? 2 : 1;
                    for (let part = 0; part < (frame < 7 ? 3 : 1); part += 1) {
                        const at = far - part * 2;
                        pen.fillRect(Math.round(size / 2 + Math.cos(angle) * at), Math.round(size / 2 + Math.sin(angle) * at), thick, thick);
                    }
                }
                await wait(42);
            }
            canvas.remove();
        }

        // While nobody has sent a code, the ball rocks now and then.
        let rocking = 0;
        setInterval(() => {
            const spot = now?.sides.theirs;
            if (!spot || spot.mon || document.hidden || isStill()) return;
            rocking = (rocking + 1) % 42;
            if (rocking <= ROCKING.length) tilt(spot.querySelector('.trade-ball'), ROCKING[rocking - 1] || [0, 0]);
        }, 80);

        const place = () => now && Object.values(now.sides).forEach((spot) => stand(spot, spot.mon));

        function nameOf(mon) {
            const gender = GENDERS[mon.gender];
            return el('b', {class: 'trade-name'}, el('span', {}, ...named(mon)),
                gender && el('span', {class: 'gender', role: 'img', 'aria-label': gender}, icon(gender.toLowerCase())));
        }

        const nobody = () => el('span', {class: 'trade-name waiting', text: 'Your partner’s Pokémon'});
        const figures = (mon) => el('p', {class: 'trade-figures'},
            el('span', {}, 'Lv ', el('b', {text: String(mon.level)})), el('span', {}, 'CP ', el('b', {text: number(mon.cp)})));

        // ---------------- The looks ----------------
        const HEADS = {mine: 'You send', theirs: 'You get'};

        const flow = () => el('span', {class: 'trade-flow', 'aria-hidden': 'true'}, el('i'), el('i'), el('i'));

        // Two Pokémon that face each other, and under each what goes there
        function faceToFace() {
            const side = (which) => {
                const mon = now.view[which];
                return el('div', {class: 'trade-side'},
                    el('p', {class: 'trade-head', text: HEADS[which]}), now.sides[which],
                    mon ? nameOf(mon) : nobody(), mon && figures(mon),
                    ...[lockLine(which), trainedLine(which)].filter(Boolean).map((text) => el('p', {class: 'trade-note', text})));
            };
            return [
                el('div', {class: 'trade-pair'}, side('mine'), flow(), side('theirs')),
                ...lines(), el('div', {class: 'trade-actions'}, ...actions()), otherWays(),
            ];
        }

        // The end is only about the new one. The old one is gone.
        const again = () => link(now.copied ? 'Copied' : 'Copy your password again', () => copy('password'), 'copy-password');
        const doneButton = () => button('Done', () => popUp.close(), {primary: true, first: true});
        function arrival() {
            const {theirs} = now.view;
            return [
                el('div', {class: 'trade-new'}, now.sides.arrived, el('p', {class: 'trade-types'}, ...theirs.types.map(({t, n}) => el('span', {class: 'px-type', style: `--type: ${typeColor(t)}`, text: n || t}))), figures(theirs)),
                ...lines(), el('div', {class: 'button-row'}, again(), doneButton()),
            ];
        }

        // After the flight, the last picture stays, with its words at the foot.
        const inTheSky = () => [el('div', {class: 'trade-end'}, el('p', {class: 'trade-title', id: 'trade-title'}, ...title()), ...lines()), again(), doneButton()];

        // ---------------- Painting ----------------
        function paint() {
            const what = step();
            const focus = document.activeElement?.closest?.('#trade-dialog [data-key]')?.dataset.key;
            const inside = box.contains(document.activeElement) || Boolean(now.done);
            if (what === 'ask' && box.dataset.step !== 'ask') now.asked = performance.now();
            const inSky = popUp.classList.contains('in-the-sky');
            box.dataset.look = inSky ? 'sky' : what === 'done' ? 'end' : 'pair';
            box.dataset.step = what;
            const back = el('button', {class: 'px-arrow previous trade-back px-notch', type: 'button', 'aria-label': 'Back'});
            back.addEventListener('click', goBack);
            const close = el('button', {class: 'icon-button px-notch', type: 'button', 'aria-label': 'Close'}, icon('close'));
            close.addEventListener('click', () => popUp.close());
            const canGoBack = what === 'passwords' || what === 'ask';
            const looks = {pair: faceToFace, end: arrival, sky: inTheSky};
            box.replaceChildren(...[
                !inSky && el('header', {}, el('div', {class: 'trade-title'}, canGoBack && back, el('h3', {id: 'trade-title'}, ...title())), close),
                ...looks[box.dataset.look](),
            ].filter(Boolean));
            const {mine, theirs, arrived} = now.sides;
            show(mine, now.view.mine);
            show(theirs, now.view.theirs, Boolean(theirs.dataset.painted));
            theirs.dataset.painted = 'true';
            if (what === 'done') show(arrived, now.view.theirs, !arrived.dataset.painted);
            if (!inside || box.classList.contains('playing')) return;
            // The same button if it is still there, or what comes next
            const next = (focus && now.fault && box.querySelector(`[data-key="${focus}"]`)) || box.querySelector('[data-first]') || box.querySelector('.px-button');
            next?.focus({preventScroll: true});
        }

        // ---------------- The end of a trade ----------------
        // One of trade_shows plays over the whole window. Its last picture stays, with the words at
        // its foot. Without a show, the ball opens in the pop-up.
        async function celebrate(trade, turn) {
            box.classList.add('playing');
            const {landed} = trade.sides;
            const land = (x, y) => {
                popUp.append(landed);
                landed.style.left = `${Math.round(x - 150)}px`;
                landed.style.top = `${Math.round(y - 264)}px`;
                show(landed, trade.view.theirs);
            };
            const plays = await window.TradeShow.play(ENDINGS[turn % ENDINGS.length], {view: trade.view, popUp, typeColor, land, sprite: (id) => call('spriteOf', id)});
            popUp.classList.toggle('in-the-sky', plays);
        }

        // A click or a key goes to the last picture. Escape closes the pop-up, as always.
        const skip = (event) => {
            if (!window.TradeShow.playing || event.key === 'Escape') return;
            event.preventDefault();
            event.stopPropagation();
            window.TradeShow.skip();
        };
        popUp.addEventListener('pointerdown', skip, true);
        document.addEventListener('keydown', skip, true);  // The button that had the focus is hidden.

        // ---------------- Wiring ----------------
        // A paste counts anywhere in the window.
        popUp.addEventListener('paste', (e) => {
            e.preventDefault();
            if (now) paste((e.clipboardData?.getData('text') || '').trim());
        });
        popUp.addEventListener('close', () => {
            const trade = now;
            trade?.sides.landed.remove();
            now = null;
            window.TradeShow.end();
            popUp.classList.remove('in-the-sky');
            box.classList.remove('playing');
            const tell = () => finished(trade?.answer, Boolean(trade?.done));
            if (trade?.busy && trade.swapping) trade.swapping.then(tell); else tell();
        });
        addEventListener('resize', place);

        return {open};
    };
})();
