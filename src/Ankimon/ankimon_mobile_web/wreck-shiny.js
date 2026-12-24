// Five more ways to blow the page apart, for the entrance of a Shiny Pokémon:
// cards, coins, foil, mirrorball and dice. How to write one is explained in wreck-3d.js.
(() => {
    'use strict';

    const {act, ink, grain, clamp, ICE, VOID, CELL} = Stage3D;
    const CIRCLE = 2 * Math.PI;

    // The dark tones of all rare Pokémon, a rainbow of colors that are equally dark, and bright
    // colors that are all as bright as gold. Safety: what flickers is light against dark. These
    // may change places as fast as they like.
    const HOLO = ['#6b4a00', '#1f5a22', '#0b5a4e', '#1f4f73', '#3d2a86', '#7a2458'].map(color => ink(color));
    const GLITTER = ['#ffb52e', '#ffb52e', '#ffb52e', '#eda828', '#eda828', '#86dcff', '#35d6a8'].map(color => ink(color));

    const ease = k => clamp(k) ** 2 * (3 - 2 * clamp(k));
    const mix = (a, b, k) => a + (b - a) * k;
    // A point on the curve from one place to another that is drawn to a third
    const curve = (from, past, to, k) => from.map((n, i) => mix(mix(n, past[i], k), mix(past[i], to[i], k), k));
    const blend = (a, b, k) => [0, 8, 16].reduce((sum, i) => sum | Math.round(mix(a >> i & 255, b >> i & 255, k)) << i, 0xff000000);
    const tonesOf = ({hit}) => hit.light.map(color => ink(color));
    // Fine patterns that move mix the dark tone with old gold, or the middle one with honey.
    const old = ([dark, mid]) => blend(dark, mid, 0.3);
    const honey = ([dark, mid]) => blend(dark, mid, 0.88);

    // Where a body has to be so that the player sees it at x, y in px although it is at the depth z
    const seen = ({eye: [ex, ey]}, x, y, z) => [ex + (x - ex) * (1 - z / 760), ey + (y - ey) * (1 - z / 760)];
    const sceneBox = ({scene}) => scene.map(n => n * CELL);
    // Where the battle text begins, in px. From there on, the page must be whole early.
    const textTop = stage => (stage.text ||= document.querySelector('#dialogue').getBoundingClientRect().top);
    // The pieces that have time for a long journey, the last to land first
    const travelers = ({pieces, power}) => pieces.filter(piece => !piece.still && piece.land > power.talk[1]).sort((a, b) => b.land - a.land);

    // ---- Cards: the page is a deck. A magician fans it, lets it run around the scene as a
    // ribbon whose cards turn over in waves, and deals it back row by row. ----

    // The gold back of a card: a lattice of diamonds with a Poké Ball in the middle
    function cardBack(x, y, depth, lit, {mx, my, tones}) {
        const [dark, mid, bright] = tones;
        if (depth < 1.2) return mid;
        const [dx, dy] = [x + 0.5 - mx, y + 0.5 - my];
        const far = Math.hypot(dx, dy);
        if (far < 8) return far > 6.8 || (far < 3 && far > 1.8) || (far > 3 && Math.abs(dy) < 0.9) ? dark : dy < 0 || far < 1.8 ? mid : bright;
        const line = Math.min(Math.abs((dx + dy + 60) % 6 - 3), Math.abs((dx - dy + 60) % 6 - 3)) < 0.6;
        return depth < 2.4 || line ? dark : old(tones);
    }

    // Who is in the hand (the cards that must be back soon), and who runs in the ribbon
    function shuffle(stage) {
        const {pieces, scene: [left, top, right, bottom]} = stage;
        const angle = ({mx, my}) => Math.atan2((my - (top + bottom) / 2) / (bottom - top), (mx - (left + right) / 2) / (right - left));
        const ribbon = travelers(stage).sort((a, b) => angle(a) - angle(b));
        const hand = pieces.filter(piece => !piece.still && !ribbon.includes(piece)).sort((a, b) => a.mx - b.mx || a.my - b.my);
        for (const list of [hand, ribbon]) list.forEach((piece, i) => (piece.place = i / list.length));
        ribbon.forEach(piece => Object.assign(piece, {runs: true, spin: 1}));
        return true;
    }

    // The ribbon runs around the scene: along the bottom it comes near, along the top it is far away.
    function ribbon(stage, u) {
        const [left, top, right, bottom] = sceneBox(stage);
        const [cos, sin] = [Math.cos(u * CIRCLE), Math.sin(u * CIRCLE)];
        const bend = n => Math.sign(n) * Math.abs(n) ** 0.55;
        const x = (left + right) / 2 + bend(cos) * ((right - left) / 2 + (cos < 0 ? left / 2 : -40));
        const y = (top + bottom) / 2 + bend(sin) * ((bottom - top) / 2 + (sin < 0 ? top / 2 : (textTop(stage) - bottom) / 2));
        return [x, y, sin < 0 ? 800 * sin - 40 : 80 * sin - 40];
    }

    function flyCard(piece, age, time, stage) {
        const {runs, place, mx, my, luck: [a]} = piece;
        stage.shuffled ||= shuffle(stage);
        let [x, y, z, roll, axis, turn] = [];
        if (runs) {
            const u = place + 0.5 + time / 60000;
            [x, y, z] = ribbon(stage, u);
            const [nx, ny] = ribbon(stage, u + 0.004);
            // It turns the shortest way into the ribbon, so some lie upside down.
            const along = Math.atan2(ny - y, nx - x);
            piece.half ??= Math.round(along / Math.PI) * Math.PI;
            roll = Math.atan2(Math.sin(along - piece.half), Math.cos(along - piece.half));
            // A wave runs along the ribbon and turns the cards over.
            const wave = time / 3400 - place * 2 + 1;
            axis = [Math.sin(roll), -Math.cos(roll), 0];
            turn = Math.PI * (Math.floor(wave) + ease((wave - Math.floor(wave)) * 2.2)) + 0.5;
        } else {
            const spread = (place * 2 - 0.9) * 0.8;
            [x, y, z] = [innerWidth * 0.55 + Math.sin(spread) * 620, innerHeight * 0.86 + 620 - Math.cos(spread) * 620, 90 + place * 40];
            [roll, axis, turn] = [spread, [0, 1, 0], Math.PI];
        }
        // While it jumps it comes near, but stays in sight.
        const go = ease((age - (runs ? 80 : 0)) / (runs ? 620 : 460));
        const near = z * go + Math.sin(go * Math.PI) * (z < -200 ? 0 : runs ? 60 + 160 * a : 60);
        const [px, py] = seen(stage, mix(mx * CELL, x, go), mix(my * CELL, y, go), near);
        return {x: px - mx * CELL, y: py - my * CELL, z: near, roll: roll * go, axis, turn: turn * go, deep: runs ? undefined : false};
    }

    // A theater: the folds of a curtain, and a stage of chequered boards that runs into the dark
    function theater(stage, time) {
        const {sky, w, h} = stage;
        const tones = tonesOf(stage);
        const floor = h * 0.52;
        sky.fill([ink(VOID[1]), tones[0], old(tones)], (column, row) => {
            const down = row - floor;
            // A spotlight falls on the middle of the stage.
            const spot = clamp(1.3 - Math.hypot((column - w * 0.5) / w * 1.7, (row - h * 0.84) / h * 3));
            if (down > 0) {
                const deep = 90 / (down + 4);
                const board = (Math.floor((column - w / 2) * deep / 28 + 50) + Math.floor(deep * 3.2)) & 1;
                return mix(0.8, board ? 1.05 + spot * 0.9 : 0.15 + spot * 0.4, clamp(down / 18));
            }
            if (down > -4) return column % 6 < 4 || down > -2 ? 2 : 1;
            const fold = Math.sin(column * 0.27 + Math.sin(row * 0.03 + column * 0.02) * 1.2 + Math.sin(time / 900 + column * 0.05) * 0.3);
            return 0.55 + fold * 0.6 + 0.75 * clamp(fold) * clamp(0.3 + row / h);
        });
    }

    // On its front a card has a gem in two corners. A second line would flicker on a white page.
    function cardFrame(x, y, depth, lit, {left, top, right, bottom, tones}) {
        if (depth < 1.2) return tones[1];
        const gem = (px, py) => Math.abs(x - px) + Math.abs(y - py);
        const near = Math.min(gem(left / CELL + 4, top / CELL + 4), gem(right / CELL - 5, bottom / CELL - 5));
        return near < 2 ? tones[1] : 0;
    }

    Wreck.ways.Shiny.push(act('cards', {
        cut: stage => stage.grid(27, 29),
        less: {crumbs: 20}, max: {crumbs: 50}, sky: theater, rim: cardFrame, back: cardBack, fly: flyCard,
        plan: ({mx, my}) => ({thick: 6, order: Math.round(my / 20) * 1000 + mx, trip: 1000}),
    }));

    // ---- Coins: each tile of the page turns over, and at the moment when only its edge shows, it
    // is a thick gold coin. The coins pile up in stacks, and each one buys back its tile. ----

    const round = (sides, radius) => Array.from({length: sides}, (_, k) => [Math.cos(k / sides * CIRCLE) * radius, Math.sin(k / sides * CIRCLE) * radius]);

    // Both sides of a coin have a sparkle inside a ring.
    function coinFace(x, y, depth, lit, {tones}) {
        const [dx, dy] = [Math.abs(x + 0.5), Math.abs(y + 0.5)];
        if (Math.sqrt(dx) + Math.sqrt(dy) < 3.05) return tones[2];
        return depth < 1.2 && lit < 0.3 ? tones[0] : depth > 1.2 && depth < 2.6 ? honey(tones) : tones[1];
    }
    const coinEdge = (u, v, depth, lit, {tones}) => (v < 1 ? tones[1] : u % 3 < 1 ? tones[0] : old(tones));

    // Where the coins lie: in towers before the menu at the side, and in low stacks below the scene
    function slotsOf(stage, count) {
        const [left, , right, bottom] = sceneBox(stage);
        const fill = stacks => Array.from({length: count}, (_, level) => stacks.filter(({room}) => room > level).map(stack => ({...stack, level}))).flat();
        const towers = (stage.hit.power === 'max' ? [0.7, 0.27] : [0.45])
            .map((part, i) => ({x: left * part, y: innerHeight - 20 - i * 40, z: -30 - 70 * i, side: i ? -1 : 1, room: left > 150 ? count : 0}));
        const stacks = Math.round((right - left) / 210);
        const room = Math.floor((textTop(stage) - bottom) / 26);
        const low = fill(Array.from({length: stacks}, (_, i) => (
            {x: mix(right, left, (i + 0.5) / stacks), y: textTop(stage) - 8 - i % 2 * 22, z: -20 - i % 2 * 90, room: Math.max(room - i % 2, 1)})));
        // The low stacks are spent first, and what they cannot hold goes to the towers.
        const high = fill(towers).slice(0, Math.max(count - low.length, Math.ceil(count * 0.6)));
        return [...high, ...low];
    }

    // The coin that is spent last lies at the bottom. Coins that must be back soon are only tossed.
    function pile(stage) {
        const kept = travelers(stage);
        const slots = slotsOf(stage, kept.length);
        kept.forEach((piece, i) => {
            const {x, y, z, level, side} = slots[i % slots.length];
            const [px, py] = seen(stage, x, y, z);
            const at = [px + (piece.luck[0] - 0.5) * 10, py - 20 * (level + 1), z + (piece.luck[1] - 0.5) * 10];
            // Safety: each coin slides in from the side at its own height. If they all came from
            // above, they would flicker past the same place.
            const past = side ? [at[0] + side * 460, at[1] - 20, at[2]] : [at[0], at[1] - 200, at[2]];
            piece.slot = {at, past, until: 920 + i * 28};
        });
        // The tiles find their own way home.
        for (const piece of stage.pieces) piece.trip = 0;
        return true;
    }

    // Where a piece is, as a tile or as a coin: [x, y, z, turn]
    function toss(stage, piece, time) {
        stage.piled ||= pile(stage);
        const {mx, my, breaks, land, slot, luck: [a, b]} = piece;
        const home = [mx * CELL, my * CELL, 0];
        if (!slot) {
            const k = clamp((time - breaks) / (land - breaks));
            return [...curve(home, [home[0], home[1] - 60 - 120 * a, 260 + 800 * b * b], home, ease(k)), CIRCLE * (k + 0.12 * Math.sin(k * CIRCLE))];
        }
        if (time < slot.until) {
            const k = clamp((time - breaks) / (slot.until - breaks));
            return [...curve(home, slot.past, slot.at, ease(k)), 1.5 * Math.PI * k];
        }
        const k = clamp((time - land + 1100) / 1100);
        return [...curve(slot.at, slot.past, home, ease(k)), 1.5 * Math.PI + 2.5 * Math.PI * k];
    }

    // It is a tile on its first quarter turn and on its last.
    const isTile = ({slot}, turn) => turn < Math.PI / 2 || turn > (slot ? 3.5 : 1.5) * Math.PI;

    function flyTile(piece, age, time, stage) {
        const [x, y, z, turn] = toss(stage, piece, time);
        return isTile(piece, turn) ? {x: x - piece.mx * CELL, y: y - piece.my * CELL, z, tilt: turn, deep: false} : null;
    }

    function flyCoin({piece, luck: [a]}, age, time, stage) {
        const [x, y, z, turn] = toss(stage, piece, time);
        return isTile(piece, turn) ? null : {x, y, z, tilt: turn + Math.PI, roll: a - 0.5, deep: false};
    }

    // A dragon's hoard: dunes of coins under a night sky. The nearer they are, the larger the coins.
    function hoard(stage, time) {
        const {sky, w, h} = stage;
        const tones = tonesOf(stage);
        const ice = ICE.map(color => ink(color));
        const dunes = [[0.66, 30, 9, 9], [0.5, 47, 12, 6], [0.36, 70, 16, 4]];
        const top = ([base, wide, tall], column) => h * base + Math.sin(column / wide + base * 40) * tall + Math.sin(column / 11 + base * 9) * 2;
        sky.fill([ink(VOID[1]), tones[0], old(tones)], (column, row) => {
            const dune = dunes.find(dune => row > top(dune, column));
            if (!dune) return 0.8 * clamp(row / h);
            const down = row - top(dune, column);
            if (down < 1.5) return 3;
            const size = dune[3];
            const line = Math.floor(down * 2.4 / size);
            const [x, y] = [(column + line % 2 * size / 2) % size - size / 2 + 0.5, (down * 2.4) % size - size / 2];
            return Math.hypot(x, y) > size * 0.44 ? 1.7 - down / 150 : 2 + clamp(1 - down / 40);
        });
        // Here and there a coin or a jewel glints, slowly.
        for (let k = 0; k < 36; k++) {
            const x = k * 0.618034 % 1 * w;
            const beat = (time / 1900 + k * 0.37) % 1;
            if (beat < 0.6) sky.gem(x, top(dunes[k % 3], x) + 4 + k * 7 % 19, beat > 0.15 && beat < 0.45 ? 1 : 0, k % 3 ? tones : ice);
        }
    }

    Wreck.ways.Shiny.push(act('coins', {
        cut: stage => stage.grid(29),
        less: {crumbs: 50}, max: {crumbs: 110}, sky: hoard, fly: flyTile,
        plan: () => ({thick: 12, trip: 0}),
        setup(stage) {
            for (const piece of stage.pieces) stage.body(round(10, 11), {piece, thick: 20, front: coinFace, back: coinFace, wall: coinEdge, fly: flyCoin});
        },
    }));

    // ---- Foil: the page is a sticker. It peels off from the corner of the Pokémon and rolls up,
    // with its gold side out. Then the roll comes back and lays the page down again. ----

    const LEAN = 1.2;    // The angle of the roll
    const STRIPS = 22;
    const [NX, NY] = [-Math.sin(LEAN), Math.cos(LEAN)];   // The way that it peels
    const LAYER = 12;    // From one layer of the roll to the next, in px
    const PEEL = 950;    // How long the page takes to peel off

    const radius = length => Math.sqrt(46 ** 2 + Math.max(length, 0) * LAYER / Math.PI);

    // How far the page has peeled off, in px, and the time for a place
    const peeled = (time, all) => (time < 0 ? 240 * clamp(1 + time / 800) : 240 + (all - 180) * (time / PEEL) ** 1.3);
    const peelsAt = (at, all) => (at < 240 ? (at / 240 - 1) * 800 : PEEL * ((at - 240) / (all - 180)) ** (1 / 1.3));

    function planFoil({mx, my}, i, stage) {
        const {w, h, hit} = stage;
        const wide = (h * NY - w * NX) / STRIPS;
        const all = stage.all = wide * STRIPS * CELL;
        const along = mx * NX + my * NY - w * NX;
        const strip = Math.floor(along / wide) + 0.5;
        const at = strip * wide * CELL;
        // The roll stops beside the scene, or halfway with `less`. The last corner still sticks under it.
        const side = stage.side = (stage.scene[0] / 2 + 4 - w) * CELL * NX + h / 2 * CELL * NY;
        const end = stage.end = hit.power === 'max' ? side + 60 : all * 0.56;
        stage.scatter(mx, my, peelsAt(at, all), at > end ? 0 : 2);
        const aside = strip * wide - along;
        return {at, still: at > end, breaks: peelsAt(at, all), order: -strip, trip: 0, thick: 4, hinge: [mx + NX * aside, my + NY * aside]};
    }

    // The place of the roll. At the end of its way it hovers and rocks. When it comes back, it is
    // where the next strip lands. Safety: it must not turn in one place, or its strips would flicker.
    function rollAt(stage, time) {
        const {all, end, side} = stage;
        const strips = stage.unrolls ||= travelers(stage);
        const [last, {land, at}] = [strips[0], strips[strips.length - 1]];
        const speed = (at - last.at) / (last.land - land || 1);
        const start = land - (end - at) / speed;
        const place = Math.min(peeled(time, all), end, at + (land - time) * speed);
        const wait = ease((time - PEEL) / 600) - ease((time - start + 600) / 600);
        return {place, away: Math.max(place - side, 0), lift: wait * 70, spin: wait * 0.35 * Math.sin((time - PEEL) / 520)};
    }

    function flyFoil(piece, age, time, stage) {
        const {at} = piece;
        const {place, away, lift, spin} = rollAt(stage, time);
        if (at >= place) return {deep: false};
        const [outer, inner] = [radius(place), radius(at)];
        const turn = CIRCLE * (outer - inner) / LAYER;
        const along = place - away * ease((place - at) / 260) - inner * Math.sin(turn + spin) - at;
        return {
            x: NX * along, y: NY * along, z: outer - inner * Math.cos(turn + spin) + lift,
            axis: [-NY, NX, 0], turn: turn + spin, size: 1 + 0.12 * clamp(turn), deep: false,
        };
    }

    // Gold with pressed sparkles. They are drawn mirrored, to stand upright once the strip has turned over.
    function foilBack(x, y, depth, lit, {tones}) {
        const [sin, cos] = [Math.sin(2 * LEAN), Math.cos(2 * LEAN)];
        const [u, v] = [x * cos + y * sin + 600, x * sin - y * cos + 600];
        const [dx, dy] = [(u + (Math.floor(v / 13) & 1) * 8) % 16 - 8, v % 13 - 6.5].map(Math.abs);
        return Math.sqrt(dx) + Math.sqrt(dy) < 2.5 ? tones[2] : (u + v) % 12 < 4 ? honey(tones) : tones[1];
    }

    // Under it one looks into a tunnel of sparkles in all colors, as in a holographic card.
    function hologram(stage, time) {
        const {w, h, x: cx, y: cy, sky} = stage;
        // How far each cell is away in the shape of a sparkle never changes.
        const away = i => Math.sqrt(Math.abs(i % w - cx)) + Math.sqrt(Math.abs((i / w | 0) - cy));
        const deep = stage.tunnel ||= Float32Array.from({length: w * h}, (_, i) => Math.log(away(i) + 1) * 5.2);
        for (let i = 0; i < deep.length; i++) {
            if (!sky.open[i]) continue;
            const ring = deep[i] + 20 - time / 1400;
            const light = grain(i % w, i / w | 0);
            if (ring % 1 > light * 0.5 + 0.12) sky.data[i] = HOLO[Math.floor(ring + light * 0.7) % HOLO.length];
        }
    }

    Wreck.ways.Shiny.push(act('foil', {
        cracks: false, strain: false, less: {crumbs: 0}, max: {crumbs: 0},
        // The strips end above the battle text, since what lies over it comes back earlier.
        cut: stage => stage.strips(STRIPS, LEAN).flatMap(shape => stage.split(shape, 0, Math.floor(textTop(stage) / CELL) - 1, 0)).filter(shape => shape.length > 2),
        plan: planFoil, fly: flyFoil, rim: () => 0, back: foilBack, sky: hologram,
    }));

    // ---- Mirrorball: the page wraps itself around a ball that hangs from the ceiling and turns.
    // The ball swings to the side, throws its lights around, and gives back one facet at a time. ----

    const FACET = 66;    // How large the pieces are on the ball, in px
    const TURN = 9000;   // How long the ball takes to turn once

    // Rows of facets around the ball, with more of them where it is wide. Gives the radius.
    function wrap(pieces, name) {
        const all = [...pieces].sort((a, b) => a.my - b.my);
        const rows = Math.max(Math.round(Math.sqrt(all.length / 1.3)), 3);
        const heights = Array.from({length: rows}, (_, i) => ((i + 0.5) / rows - 0.5) * Math.PI);
        const sum = heights.reduce((total, height) => total + Math.cos(height), 0);
        let [from, share] = [0, 0];
        heights.forEach((height, row) => {
            share += Math.cos(height) / sum;
            const to = Math.round(share * all.length);
            all.slice(from, to).sort((a, b) => a.mx - b.mx).forEach((piece, i) => (piece[name] = [height, ((i + 0.5) / (to - from) - 0.5) * CIRCLE]));
            from = to;
        });
        return FACET * rows / Math.PI * 1.04;
    }

    // Some facets must be back soon. Then the others close the ball again.
    function buildBall(stage) {
        const flying = stage.pieces.filter(piece => !piece.still);
        for (const piece of flying) {
            const [short, long] = [piece.right - piece.left, piece.bottom - piece.top].sort((a, b) => a - b);
            piece.small = FACET * Math.min(1.2 / short, 1.55 / long);
        }
        return [wrap(flying, 'first'), wrap(travelers(stage), 'then')];
    }

    // Where the ball hangs. It forms far away, comes near, and then swings to the side of the scene.
    function ballAt(stage, time) {
        const [left, , right, bottom] = sceneBox(stage);
        const k = ease((time - 950) / 900);
        const radius = mix(...(stage.ball ||= buildBall(stage)), k);
        const text = textTop(stage);
        const aside = left > 150 ? [left / 2, innerHeight * 0.48, left * 0.42] : [innerWidth / 2, (bottom + text) / 2, (text - bottom) * 0.4];
        const far = 760 - 760 * radius / aside[2];
        const near = [mix(left, right, stage.hit.power === 'max' ? 0.45 : 0.68), innerHeight * 0.87];
        const z = mix(mix(-1700, 130, ease((time - 380) / 600)), far, k);
        const [x, y] = seen(stage, mix(near[0], aside[0], k) + Math.sin(time / 640) * 10 * k, mix(near[1], aside[1], k) + 90 * Math.sin(k * Math.PI), z);
        // In the end the chain pulls the empty ball up.
        const pulled = ease((time - stage.power.rest[1] + 900) / 900);
        return {x, y, z, radius, k, pulled, turn: time / TURN * CIRCLE};
    }

    function flyFacet(piece, age, time, stage) {
        const ball = ballAt(stage, time);
        const {mx, my, first, then = first, small, luck: [a, b]} = piece;
        const [height, around] = first.map((n, i) => mix(n, then[i], ball.k));
        const go = ease((age + 60 - 120 * a) / 560);
        const turn = around + ball.turn;
        const wide = Math.cos(height) * ball.radius;
        const [x, y, z] = [ball.x + Math.sin(turn) * wide, ball.y + Math.sin(height) * ball.radius, ball.z + Math.cos(turn) * wide];
        return {
            x: (x - mx * CELL) * go, y: (y - my * CELL) * go, z: z * go + (100 + 200 * b) * Math.sin(go * Math.PI),
            axis: [0, 1, 0], turn: turn * go, tilt: -height * go, swing: Math.PI * go, size: mix(1, small, go), deep: false,
        };
    }

    // Behind the facets hangs a ball of old gold, so that one does not see through the gaps. It
    // shrinks once half of them have left.
    const lamp = (x, y, depth, lit, {tones}) => (1.25 - Math.hypot(x + 6, y + 7) / 22 > grain(x, y) ? old(tones) : tones[0]);
    function flyLamp(body, age, time, stage) {
        const {x, y, z, radius} = ballAt(stage, time);
        const facets = travelers(stage);
        const left = facets.filter(({land, trip}) => time < land - trip).length / facets.length;
        body.full = mix(body.full ?? 1, clamp(left * 2), 0.12);
        return time < 420 || body.full < 0.1 ? null : {x, y, z, size: body.full * radius * 0.93 / 64, deep: false};
    }

    // The back of each piece has many small mirrors.
    function mirror(x, y, depth, lit, {id, tones}) {
        const tile = Math.floor(x / 7) * 31 + Math.floor(y / 7) * 17 + id * 7;
        if (x % 7 === 0 || y % 7 === 0) return honey(tones);
        return tile % 19 === 0 && (x + y) % 7 < 4 ? tones[2] : GLITTER[tile * tile % 23 % 7];
    }
    const thinRim = (x, y, depth, lit, {tones}) => (depth < 1.2 ? tones[1] : 0);

    // A dance floor whose tiles change their colors, and a wall with the lights of the ball
    function disco(stage, time) {
        const {sky, w, h} = stage;
        const ball = ballAt(stage, time);
        const [cx, cy] = stage.project(ball.x, ball.y, ball.z);
        const floor = h * 0.55;
        for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) {
            if (!sky.open[i]) continue;
            const down = y - floor;
            const light = grain(x, y);
            if (down > 0) {
                const deep = 70 / (down + 4);
                const [u, v] = [(x - w / 2) * deep / 24 + 60, deep * 2 + 0.2];
                const tile = Math.floor(u) * 7 + Math.floor(v) * 13;
                const edge = Math.min(u % 1, 1 - u % 1, v % 1, 1 - v % 1) < 0.07;
                const lit = Math.sin(tile * 1.7 + time / 700) * 0.5 + 0.5;
                if (!edge && lit * clamp(down / 24) > light * 0.9) sky.data[i] = HOLO[(tile + Math.floor(time / 1500 + tile * 0.37)) % HOLO.length];
            } else {
                // Rays fan out from the ball.
                const ray = (Math.atan2(y - cy, x - cx) / CIRCLE + 1) * 14 + time / 1600;
                if (ray % 1 < 0.42 && light < 0.55 - Math.hypot(x - cx, y - cy) / 260) sky.data[i] = HOLO[Math.floor(ray) % HOLO.length];
            }
        }
        // The spots of light on the wall turn with the ball.
        for (let k = 0; k < 54; k++) {
            const turn = (k * 0.618034 + time / TURN) % 1 * CIRCLE;
            if (Math.cos(turn) < 0.12) continue;
            const x = cx - Math.tan(turn) * 60;
            const y = cy + (k * 0.754878 % 1 - 0.6) * 130 / Math.cos(turn) ** 0.5;
            if (y < floor) sky.ring(x, y, 0, 2 + 1.5 / Math.cos(turn) ** 0.4, HOLO[k % HOLO.length], 0.8);
        }
    }

    // The chain, which pulls the hook up in the end. The menu at the side gets some of the light if it still stands.
    function hangBall(stage, time) {
        const {front, project, sky, w, hit, scene} = stage;
        if (time < 500) return;
        const ball = ballAt(stage, time);
        const [x, y, scale] = project(ball.x, ball.y - ball.radius, ball.z);
        const left = 1 - ball.pulled;
        const tones = tonesOf(stage);
        if (hit.power === 'less') for (let k = 0; k < 30; k++) {
            const turn = (k * 0.618034 + time / TURN) % 1 * CIRCLE;
            if (Math.cos(turn) < 0.2) continue;
            const [px, py] = [x - Math.tan(turn) * 34, y + 26 + (k * 0.754878 % 1 - 0.5) * 150].map(Math.round);
            for (let i = 0; i < 24; i++) {
                const [column, row] = [px + i % 6, py + (i / 6 | 0)];
                if (column < scene[0] && !sky.open[row * w + column]) front.dot(column, row, ink(HOLO[k % HOLO.length], 150 * ball.k * left));
            }
        }
        for (let row = Math.floor(y * left); row > 0; row--) front.dot(x + (row % 4 < 2 ? 0 : 1), row, row % 4 === 1 ? tones[1] : tones[0]);
        front.ring(x, y * left, 0, 5 * scale, old(tones), 0.5);
    }

    Wreck.ways.Shiny.push(act('mirrorball', {
        cut: stage => stage.grid(27),
        less: {crumbs: 40}, max: {crumbs: 90}, sky: disco, front: hangBall, fly: flyFacet, back: mirror, rim: thinRim,
        setup: stage => stage.body(round(20, 16), {front: lamp, thick: 1, fly: flyLamp}),
        // One lands here and one there. In a row they would flicker past the places of the others.
        plan: ({luck}, i, {hit}) => ({thick: 6, trip: hit.power === 'max' ? 1200 : 800, order: luck[2]}),
    }));

    // ---- Dice: the tiles of the page come out of the wall as golden dice. They tumble onto a
    // table, pile up, and hop back into the wall one by one. ----

    // The dots of a number from 1 to 6 on a face. Blocks that are too flat for a die have none.
    function dots(number, x, y, wide, high) {
        if (Math.abs(wide - high) > 7) return false;
        const at = (a, b) => Math.hypot(x + 0.5 - Math.round(wide * a), y + 0.5 - Math.round(high * b)) < 2.9;
        return (number % 2 && at(0.5, 0.5)) || (number > 1 && (at(0.25, 0.25) || at(0.75, 0.75))) || (number > 3 && (at(0.25, 0.75) || at(0.75, 0.25)))
            || (number > 5 && (at(0.25, 0.5) || at(0.75, 0.5)));
    }
    function dieBack(x, y, depth, lit, {id, tones, left, top, right, bottom}) {
        if (depth < 1.2) return honey(tones);
        return dots(id % 6 + 1, x - left / CELL, y - top / CELL, (right - left) / CELL, (bottom - top) / CELL) ? tones[0] : tones[1];
    }
    // Two of the sides are in the light, and two are in the shade.
    function dieSide(u, v, depth, lit, {id, tones, left, top, right, bottom, thick}) {
        const [wide, high] = [right - left, bottom - top].map(n => n / CELL);
        const dot = Math.abs(wide - high) < 4 && dots((id + (lit > 0 ? 2 : 4)) % 6 + 1, u, v, wide, thick / CELL);
        return blend(tones[0], tones[1], (lit > 0 ? 0.76 : 0.45) - (dot ? 0.24 : 0));
    }

    // Safety: a bright rim around the dark page would flicker while the die turns.
    const dieRim = (x, y, depth, lit, {tones}) => (depth < 1.2 ? blend(tones[0], tones[1], 0.15) : 0);

    // Where the dice come to lie: a small pile before the menu at the side, and three rows that
    // lie scattered over the table, far behind the page. The first in each list are used last.
    function setTable(stage) {
        const {pieces, hit, scene, eye: [, ey], random} = stage;
        const [left, , right] = sceneBox(stage);
        const max = hit.power === 'max';
        const pile = Array.from({length: left > 150 ? max ? 8 : 6 : 0}, (_, i) => {
            const [column, level] = i < 3 ? [i, 0] : i < 6 ? [i - 3, 1] : [i - 5.5, 2];
            return {at: [left / 2 + (column - 1) * 78, innerHeight - 14 - level * 74, 0], tall: 74, past: (scene[1] + scene[3]) / 2 * CELL - 160};
        });
        // Only real dice go on the pile. Flat blocks lie on the table.
        const flat = ({left, top, right, bottom}) => Math.abs(right - left - bottom + top) > 28;
        const dice = travelers(stage).filter(piece => !flat(piece)).slice(0, pile.length);
        const others = travelers(stage).filter(piece => !dice.includes(piece));
        // The table is so high that the first row shows above the battle text.
        const ground = ey + (textTop(stage) - 12 - ey) / 0.644;
        const lying = others.map((piece, i) => {
            const z = [-420, -700, -1100][i % 3];
            const [x] = seen(stage, mix(max ? 20 : mix(left, right, 0.3), right, (i + 0.2 + 0.6 * random()) / others.length), 0, z);
            return {at: [x, ground, z], tall: 96};
        });
        for (const [list, slots] of [[dice, pile], [others, lying]]) list.forEach((piece, i) => (piece.slot = {...slots[i], from: 560 + i * 34}));
        for (const piece of pieces) piece.trip = 0;
        return true;
    }

    // Where the middle of a die is on its journey `k` from the wall to its slot, how it is turned
    // and how large it is. Safety: it turns over once at most, or its faces and dots would
    // flicker. A die that must be back soon has no slot and only sways before the page.
    function roll({slot, thick, left, top, right, bottom, luck: [a, b, c]}, wall, k) {
        const on = ease(k);
        if (!slot) return {middle: curve(wall, wall, [wall[0] + (b - 0.5) * 120, wall[1] - 10, 90 + 170 * c], on), turns: [(0.75 * a - 0.3) * on, 0, (c - 0.5) * on], size: 1};
        const [tilt, swing] = [a < 0.5 ? -1 : 1, Math.floor(b * 3 - 1)];
        const size = slot.tall / Math.max(right - left, bottom - top, thick);
        // Lying on a side, it is as high as it is thick or wide.
        const goal = [slot.at[0], slot.at[1] - (swing ? right - left : thick) * size / 2, slot.at[2]];
        // To the pile it passes behind the scene, and not over the tiles.
        const past = slot.past ? [mix(goal[0], wall[0], 0.3), slot.past, 60] : wall.map((n, i) => mix(n, goal[i], 0.5));
        return {middle: curve(wall, past, goal, on), turns: [tilt * on * Math.PI / 2, swing * on * Math.PI / 2, (c - 0.5) * 0.5 * on], size: mix(1, size, on)};
    }

    function flyDie(piece, age, time, stage) {
        stage.laid ||= setTable(stage);
        const {mx, my, thick, breaks, land, slot, luck: [a]} = piece;
        // It comes out of the wall straight, and goes in straight.
        const out = Math.min(0.3 + 0.7 * ease(age / 360), ease((land - time) / 260)) * thick * (0.5 + 0.7 * a);
        const [leave, back] = [Math.max(breaks + 360, slot ? slot.from : 0), land - 220];
        const [there, home] = slot ? [660, 900] : Array(2).fill((back - leave) / 2);
        const k = clamp(Math.min((time - leave) / there, (back - time) / home));
        const {middle, turns: [tilt, swing, yaw], size} = roll(piece, [mx * CELL, my * CELL, out - thick / 2], k);
        // It bounces once on the table.
        const hop = slot && time < leave + there ? 60 * Math.abs(Math.sin(k ** 1.4 * CIRCLE)) * (1 - k) : 0;
        // A body turns around its front, so the front goes where it must be for the middle to stay.
        const [nx, ny, nz] = [Math.sin(swing), -Math.cos(swing) * Math.sin(tilt), Math.cos(swing) * Math.cos(tilt)].map(n => n * thick / 2 * size);
        return {
            x: middle[0] - mx * CELL + nx * Math.cos(yaw) + nz * Math.sin(yaw), y: middle[1] - hop - my * CELL + ny,
            z: middle[2] + nz * Math.cos(yaw) - nx * Math.sin(yaw),
            axis: [0, 1, 0], turn: yaw, tilt, swing, size, deep: middle[2] + thick / 2 < -20,
        };
    }

    // A game table of green felt with a pattern of gold, under strings of lights
    function fair(stage, time) {
        const {sky, w, h, pieces, project} = stage;
        const tones = tonesOf(stage);
        const [gold, night, felt, edge] = [old(tones), ink(VOID[1]), HOLO[1], Math.ceil(h * 0.5)];
        for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) {
            if (!sky.open[i]) continue;
            const down = y - edge;
            const light = grain(x, y);
            if (down < 0 && 0.9 * clamp(y / edge - 0.3) > light) sky.data[i] = night;
            if (down < 0) continue;
            const deep = 80 / (down + 6);
            const line = Math.abs(Math.abs(((x - w / 2) * deep / 46 + 50) % 1 - 0.5) + Math.abs(deep * 2.4 % 1 - 0.5) - 0.42);
            if (down < 2 || (down > 3 && deep < 3 && line < 0.035 * (1 + deep))) sky.data[i] = gold;
            else if (down < 4) sky.data[i] = tones[0];
            else if (0.35 + 0.6 * clamp(down / 60) > light) sky.data[i] = felt;
        }
        // Each die throws a shadow on the felt.
        for (const {where, slot} of pieces) if (where && slot && where[2] < -80) {
            const [x, y, scale] = project(where[0] - 14, slot.at[1], where[2]);
            if (y > edge + 6) sky.ring(x, y, 0, 17 * scale, ink(VOID[0]), 0.26);
        }
        for (let string = 0; string < 5; string++) for (let x = string * 3; x < w; x++) {
            // The strings hang between posts, and sway a little.
            const slack = 1 - ((x + string * 31) % 62 / 31 - 1) ** 2;
            const y = 14 + string * 17 + slack * (10 + Math.sin(time / 1100 + string) * 1.5);
            if (y < edge) sky.dot(x, y, tones[0]);
            if ((x + string * 5) % 11 === 0 && y < edge - 4) sky.gem(x, y + 2, 1, [HOLO[(x + string) % 6], GLITTER[(x + string * 3) % 7], tones[2]]);
        }
    }

    Wreck.ways.Shiny.push(act('dice', {
        cut: stage => stage.grid(30),
        less: {crumbs: 20}, max: {crumbs: 40}, sky: fair, fly: flyDie, back: dieBack, wall: dieSide, rim: dieRim,
        plan: () => ({thick: 112, trip: 0}),
        strain: ({luck: [a], thick}, k) => ({z: 0.3 * k * thick * (0.5 + 0.7 * a), deep: false}),
    }));
})();
