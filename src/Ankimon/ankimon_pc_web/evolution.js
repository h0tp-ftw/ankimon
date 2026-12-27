// The Evolution tab: the stages before a Pokémon, itself, and all that it can become.
//
//   const {draw, choices, fit} = evolutionTree({el, setSprite, typeColor, nameNodes});
//
// `draw` makes the tree of one Pokémon, and `fit` gives it the size of its place. `choices`
// makes the tiles of the pop-up that asks which one. What the player hasn't caught is hidden,
// and the links are drawn, as on the Discovery Map in the Ankidex: dashed until a step can
// happen, then solid, with sparks.
(() => {
    'use strict';

    window.evolutionTree = ({el, setSprite, typeColor, nameNodes}) => {
        const FRAME = 14;     // What a tile is larger than its sprite
        const SMALLEST = 40;  // A tile in a low window
        const ROOMY = 60;     // A tile that has room for the stages before this one, too
        const SPARK = {width: 4, length: 16, dashes: '4 4 8', gap: 128};  // As in ankidex.js

        const plans = new WeakMap();    // What a tree links
        const pictures = new WeakMap(); // The sprite in a tile

        // ---------------- Drawing ----------------
        function pictureOf({sprite, art, dex = 2}) {
            const image = el('img', {alt: '', draggable: 'false'});
            const state = ['px-silhouette', 'px-silhouette seen', 'caught'][dex];
            const tile = el('i', {class: `evo-tile px-notch ${state}`}, image);
            // `art` is what can be seen of the first frame. An animation needs all of its place.
            const [x, y, w, h, width, height] = art || [0, 0, 96, 96, 96, 96];
            const part = /\.gif$/.test(sprite || '') ? [0, 0, width, height] : [x, y, w, h];
            pictures.set(tile, {image, part, width});
            setSprite(image, sprite);
            return tile;
        }

        // A name shows once the player has met the Pokémon.
        const nameOf = ({n, id, dex = 2, shiny, gift}) => el('b', {}, ...(dex ? nameNodes(n, shiny, gift) : [window.pixelUnknown(id)]));

        // What is done is dim and has a tick.
        const needOf = ({dex}) => ({text, met, is_region: isRegion}) => el('span', {class: met ? 'done' : ''},
            isRegion && !met && !dex ? `${text} to find out` : text,
            met && el('i', {class: 'tick', role: 'img', 'aria-label': 'Done'}));

        // One of several can be picked. pc.js marks it, and its Evolve button is about it.
        const pickOf = ({id}) => ({class: 'evo px-tile', 'data-act': 'pick', 'data-species': String(id), 'data-key': `evo-${id}`, 'aria-pressed': 'false'});

        const choices = ({evolution: {routes}}) => routes.map((route) => {
            const image = el('img', {alt: ''});
            setSprite(image, route.sprite);
            const known = ['px-silhouette', 'px-silhouette seen', ''][route.dex ?? 2];
            return el('button', {class: 'evo-choice px-tile', 'data-choice': String(route.id), 'aria-disabled': !route.now && 'true'},
                el('i', {class: `picture ${known}`}, image), nameOf(route), el('span', {text: route.note}));
        });

        function draw(mon) {
            const {routes, line, colors} = mon.evolution;
            const self = {n: mon.species, sprite: mon.sprite, art: mon.art, type: mon.types[0]?.t, shiny: mon.shiny, gift: mon.gift};
            // More than three don't fit side by side. Only Eevee has more, and it is a first stage.
            const isList = routes.length > 3;
            const stages = isList ? [self] : [...line, self];
            const stageRows = stages.map((stage) => el('div', {class: `evo-stage${stage === self ? ' here' : ''}`}, pictureOf(stage), nameOf(stage)));
            const isChoice = routes.length > 1;
            const routeRows = routes.map((route) => el(isChoice ? 'button' : 'div', isChoice ? pickOf(route) : {class: 'evo'}, pictureOf(route),
                el('span', {class: 'words'}, nameOf(route), ...route.needs.map(needOf(route)))));
            const tree = el('div', {class: `evo-${isList ? 'list' : 'tree'}${colors ? ' type-colors' : ''}`, 'data-evolutions': '', style: `--count: ${routes.length}`},
                ...stageRows, el('div', {class: 'evo-rows'}, ...routeRows));
            plans.set(tree, {
                isList,
                // A link has the color of the Pokémon that it comes from.
                groups: stageRows.map((from, i) => ({
                    from,
                    type: stages[i].type,
                    ends: i + 1 < stageRows.length ? [{row: stageRows[i + 1], met: true}] : routeRows.map((row, n) => ({row, met: routes[n].now})),
                })),
            });
            return tree;
        }

        // ---------------- Size ----------------
        // The largest tiles that fit, then links as long as the rest allows, and what is still
        // free goes above and below. In a low window the stages before this one make room, and
        // then itself, too: its large picture is right above.
        function fit(body) {
            const tree = body.querySelector('[data-evolutions]');
            if (!tree) return;
            const {isList} = plans.get(tree);
            const [shortest, longest] = isList ? [1, 20] : [24, 64];
            const tiles = [...tree.querySelectorAll('.evo-tile')];
            const words = [...tree.querySelectorAll('.words')];
            const set = (all, size, gap, isBare = false) => {
                tree.classList.toggle('short', !all);
                tree.classList.toggle('bare', isBare);
                tree.style.setProperty('--size', `${size}px`);
                tree.style.setProperty('--gap', `${gap}px`);
                tree.style.marginTop = '';
                return body.scrollHeight <= body.clientHeight;
            };
            const heightOfWords = () => words.reduce((sum, part) => sum + part.offsetHeight, 0);
            const gapFor = (size) => Math.max(shortest, Math.round((size * shortest) / ROOMY));

            set(false, SMALLEST, shortest);
            const least = heightOfWords();  // A tile never makes words wrap.
            // No larger than the sprites are, or they would float in it, nor than its column.
            const own = tiles.filter((tile) => tile.closest('.evo')).flatMap((tile) => pictures.get(tile).part.slice(2));
            const column = isList ? Infinity : tree.querySelector('.evo-rows').clientWidth / words.length - 14;
            const largest = Math.floor(Math.min(Math.max(ROOMY, Math.min(96, Math.max(...own)) + FRAME), column));
            const choices = [];
            for (let size = largest; size >= ROOMY; size -= 2) choices.push([true, size, gapFor(size)]);
            for (let size = largest; size >= SMALLEST; size -= 2) choices.push([false, size, gapFor(size)]);
            if (!isList) {
                // Three evolutions in a low window: shorter links, and at last without itself.
                for (let gap = shortest - 2; gap >= 8; gap -= 2) choices.push([false, SMALLEST, gap]);
                for (let size = largest; size >= 26; size -= 2) choices.push([false, size, 8, true]);
            }
            const [all, size, narrowest, isBare] = choices.find((choice) => set(...choice) && heightOfWords() <= least) || [false, SMALLEST, shortest, true];
            let gap = narrowest;
            while (gap < longest && set(all, size, gap + 2, isBare)) gap += 2;
            set(all, size, gap, isBare);
            const free = body.getBoundingClientRect().bottom - tree.getBoundingClientRect().bottom;
            if (free > 1) tree.style.marginTop = `${Math.floor(free / 2)}px`;
            tiles.forEach(placeSprite);
            drawLinks(tree);
        }

        // What can be seen of a sprite is in the middle of its tile.
        function placeSprite(tile) {
            const {image, part: [x, y, w, h], width} = pictures.get(tile);
            const size = tile.clientWidth;
            if (!size) return;
            const scale = Math.min(1, (size - FRAME) / Math.max(w, h));
            image.style.width = `${width * scale}px`;
            image.style.left = `${size / 2 - (x + w / 2) * scale}px`;
            image.style.top = `${size / 2 - (y + h / 2) * scale}px`;
            image.style.imageRendering = scale < 1 ? 'auto' : '';
        }

        // ---------------- Links ----------------
        const lengthOf = (points) => points.slice(1).reduce((sum, [x, y], i) => sum + Math.abs(x - points[i][0]) + Math.abs(y - points[i][1]), 0);
        const pathOf = (points) => `M${points.map((point) => point.join(' ')).join('L')}`;

        function drawLinks(tree) {
            tree.querySelector(':scope > svg')?.remove();
            const {isList, groups} = plans.get(tree);
            const origin = tree.getBoundingClientRect();
            // Where a link meets a tile, or the name while sprites are hidden
            const placeOf = (row) => {
                const tile = row.querySelector('.evo-tile');
                const isHidden = !tile.getClientRects().length;
                const {left, right, top, bottom} = (isHidden ? row.querySelector('b') : tile).getBoundingClientRect();
                const [x, y, space] = [left - origin.left, top - origin.top, isHidden ? 6 : 0];
                return {
                    left: Math.round(x - space),
                    top: Math.round(y - space),
                    bottom: Math.round(y + bottom - top + space),
                    x: Math.round(x + (right - left) / 2),
                    y: Math.round(y + (bottom - top) / 2),
                };
            };
            const dashed = [], solid = [], sparks = [];
            // Dashes end with a whole one, or with a gap if another line goes on from there.
            const line = (points, met, type, goesOn = false) => {
                const length = lengthOf(points);
                if (length <= 0) return;
                let style = `--type: ${typeColor(type)}`;
                if (!met) {
                    const dash = length < 20 && !goesOn ? 4 : 8;
                    const rest = goesOn ? length : length - dash;
                    const step = rest / Math.max(1, Math.round(rest / (2 * dash)));
                    style += `; stroke-dasharray: ${dash} ${Math.max(0, step - dash)}`;
                }
                (met ? solid : dashed).push({class: `px-path active${met ? ' met' : ''}`, d: pathOf(points), style});
            };

            const arrival = new Map();  // How far a spark has come when it gets to a Pokémon
            for (const {from, type, ends} of groups) {
                const isBare = tree.matches('.bare') && from.matches('.here');
                if (!isBare && !from.getClientRects().length) continue;
                const start = isBare ? {left: 0, bottom: 0, x: Math.round(origin.width / 2)} : placeOf(from);
                const places = ends.map((end) => ({...end, ...placeOf(end.row)}));
                const met = places.filter((end) => end.met);
                let routeTo;
                if (isList) {
                    const x = start.left + 10;
                    const lastMet = Math.max(start.bottom, ...met.map((end) => end.y));
                    line([[x, lastMet], [x, Math.max(...places.map((end) => end.y))]], false, type);
                    line([[x, start.bottom], [x, lastMet]], true, type);
                    for (const end of places) line([[x, end.y], [end.left, end.y]], end.met, type);
                    routeTo = (end) => [[x, start.bottom], [x, end.y], [end.left, end.y]];
                } else {
                    const {x, bottom} = start;
                    const top = Math.min(...places.map((end) => end.top));
                    const fork = places.length > 1 ? bottom + Math.round((top - bottom) / 2) : top;
                    const arm = (end) => (Math.abs(end.x - x) < 2 ? [[x, fork], [x, top]] : [[x, fork], [end.x, fork], [end.x, top]]);
                    line([[x, bottom], [x, fork]], met.length > 0, type, places.length > 1);
                    if (places.length > 1) for (const end of places) line(arm(end), end.met, type);
                    routeTo = (end) => [[x, bottom], ...arm(end)];
                }
                const come = arrival.get(from) ?? 0;
                for (const end of met) {
                    const points = routeTo(end);
                    arrival.set(end.row, come + lengthOf(points));
                    sparks.push({
                        class: 'px-spark active',
                        d: pathOf(points),
                        'stroke-dasharray': `${SPARK.dashes} ${SPARK.gap - SPARK.length}`,
                        style: `--type: ${typeColor(type)}; --width: ${SPARK.width}px; --gap: ${SPARK.gap}px; --from: ${SPARK.length + come}px`,
                    });
                }
            }
            const make = (tag, attributes) => {
                const part = document.createElementNS('http://www.w3.org/2000/svg', tag);
                for (const [key, value] of Object.entries(attributes)) part.setAttribute(key, value);
                return part;
            };
            const picture = make('svg', {'aria-hidden': 'true'});
            picture.append(...[...dashed, ...solid, ...sparks].map((attributes) => make('path', attributes)));
            tree.prepend(picture);
        }

        return {draw, choices, fit};
    };
})();
