// A trade as a song. The own Pokémon plays a scale on a giant piano above a sleeping city, and five golden
// strings rise out of it and run across the sky. Along them comes one large note. It drops onto a key and
// unfolds into the new Pokémon. One calls, the other answers, and they land on one chord that lights up the
// whole city. Then the own one leaps up into the strings, looks back, and stays in the song as a note.
(() => {
    'use strict';

    // 120 beats a minute. Everything that lands does so on a beat, or on an even part of one.
    const [LENGTH, BOUNCE, ARRIVE, CALL, ANSWER, CHORD, PERCH, WAVE, NOTE, LAST] = [6500, 1750, 2250, 3000, 3500, 4000, 4750, 5000, 5500, 6000];
    const FLY = 350;  // As long as a note takes from its key to its place in the sky
    const TURN = 230;  // As long as a note takes to become a Pokémon, or a Pokémon to become a note

    const NIGHT = {
        sky: [[0, '#040a28'], [0.1, '#040a28'], [0.2, '#081646'], [0.36, '#081646'], [0.46, '#0f2872'], [0.6, '#0f2872'], [0.7, '#1c46a6'], [0.8, '#1c46a6'], [0.9, '#3f78d6'], [1, '#3f78d6']],
        star: ['#4f6fc4', '#cfe0ff'], dim: ['#9397cc', '#595d9c'], halo: '',
        far: ['#1c4296', '#2857b4', '#4a7fd8'], near: ['#0a1a4c', '#17317a', '#060f30', '#132a66'], lamp: ['#ffd27a', '#fff0be'], mast: '#ff5a4e',
        string: '#e6bd62', ink: '#fff3d6', edge: '#050a22', rim: '#050a22',
        lacquer: ['#11142c', '#1b2146', '#2d3870', '#5f7cc8', '#070816'], gold: ['#d9a441', '#ffe39a'], felt: ['#c2314a', '#6f1830'],
        white: ['#8b83a0', '#bdb1b6', '#ddd1c6', '#efe5d3', '#faf2e0'], shine: '#ffffff', gap: '#1a1a3a', wall: '#8d8296',
        face: ['#fffaf0', '#cbbda9', '#8f8290'], black: ['#15172e', '#2b3056', '#8b99d6', '#080916'], cast: '#9a8f9c', shade: '#1d1a38',
    };
    const MORNING = {
        sky: [[0, '#4fa9e2'], [0.12, '#4fa9e2'], [0.22, '#7cc6ee'], [0.38, '#7cc6ee'], [0.48, '#b2e2f0'], [0.6, '#b2e2f0'], [0.7, '#fbf0c0'], [0.8, '#fbf0c0'], [0.9, '#ffd98a'], [1, '#ffd98a']],
        star: ['#ffffff', '#ffffff'], dim: ['#dce9f8', '#b4d2ef'], halo: '#3a2140',
        far: ['#a9d0e0', '#c9e6ea', '#e6f6ee'], near: ['#5688b8', '#86b4d8', '#3f6c9e', '#467aac'], lamp: ['#ffe48c', '#fffbe0'], mast: '#e8443c',
        string: '#a8631c', ink: '#2c2350', edge: '#2c2350', rim: '#fdf6dc',
        lacquer: ['#7a2c28', '#943c30', '#b85a40', '#f0a878', '#4e1a20'], gold: ['#e8b048', '#fff0b0'], felt: ['#2f8a5c', '#1c5a40'],
        white: ['#a99aa8', '#d2c6c6', '#ece4da', '#f8f3ea', '#ffffff'], shine: '#ffffff', gap: '#5a3c4a', wall: '#a8979c',
        face: ['#ffffff', '#ddd0c2', '#a8948f'], black: ['#33233a', '#543e5c', '#c0a6c8', '#1c1222'], cast: '#b9abb0', shade: '#5a4258',
    };

    const CLEF = [
        '......XX...', '.....XXXX..', '.....XX.X..', '....XX..X..', '....X...X..', '....X..XX..', '....X..XX..', '....X.XX...', '....XXXX...', '...XXXX....',
        '..XXXX.....', '.XXXXX.....', '.XX..X.....', 'XX...X.....', 'XX..XXXX...', 'X..XXXXXX..', 'X.XX..X.XX.', 'X.XX..X..X.', 'X.XX..X..X.', 'XX.X...X.X.',
        '.XX....XXX.', '..XX...XX..', '...XXXXX...', '.......X...', '.......X...', '..XX...X...', '.XXXX..X...', '.XXXX..X...', '..X...XX...', '...XXXX....',
    ];
    const HEADS = {
        4: [['..HHX.', '.XXXXX', 'XXXXX.', '.DDD..'], ['..XXX.', '.XooXX', 'XXooX.', '.XXX..']],
        5: [['..HHXX.', '.HXXXXX', 'XXXXXXX', 'XXXXXD.', '.DDDD..'], ['..XXXX.', '.XXooXX', 'XXoooXX', 'XXooXX.', '.XXXX..']],
    };
    const hex = (color) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16));
    const blend = (a, b, k) => [0, 1, 2].map((i) => Math.round(a[i] + (b[i] - a[i]) * k));
    const css = (color) => `rgb(${color.join()})`;
    const WHITE = [255, 255, 255];
    // How loud a note still is, `s` ms after it began: up at once, and slowly down
    const ring = (s, long) => (s < 0 ? 0 : s < 90 ? 0.5 + 0.5 * (s / 90) : s < 200 ? 1 : Math.max(0, 1 - (s - 200) / long) ** 1.6);

    // A small picture from rows of letters, with a line around it
    function glyph(stage, rows, colors, edge) {
        const target = stage.canvas(rows[0].length + 2, rows.length + 2), g = stage.context(target);
        const each = (draw) => rows.forEach((row, y) => [...row].forEach((letter, x) => { if (letter !== '.') draw(x, y, letter); }));
        g.fillStyle = edge;
        each((x, y) => { g.fillRect(x, y + 1, 3, 1); g.fillRect(x + 1, y, 1, 3); });
        each((x, y, letter) => { g.fillStyle = colors[letter] || colors.X; g.fillRect(x + 1, y + 1, 1, 1); });
        return target;
    }

    // The note that one of them can be, with a head of 9 cells at size 1. Drawn anew for every size, so that its
    // pixels are never larger than those of the rest. `x` and `head` are the middle of its head in the picture.
    function eighth(stage, size, colors, edge) {
        const [rx, ry, tall, thick] = [4.3 * size, 3.1 * size, 15 * size, Math.round(1.6 * size)], right = Math.round(rx * 0.95);
        const [left, up] = [Math.ceil(rx), Math.round(tall)], rows = [];
        for (let y = -up; y <= Math.ceil(ry); y += 1) {
            let row = '';
            const k = (y + up) / (tall * 0.76), bow = 6.6 * size * (k < 0.66 ? Math.sin((k / 0.66) * Math.PI / 2) ** 1.2 : 1 - ((k - 0.66) / 0.34) ** 2 * 0.3), half = (1 - k) * 1.5 * size + 0.6;
            for (let x = -left; x <= right + Math.ceil(7.6 * size); x += 1) {
                const [u, v] = [(x * 0.92 - y * 0.39) / rx, (x * 0.39 + y * 0.92) / ry];
                if (u * u + v * v <= 1) row += (u + 0.3) ** 2 + (v + 0.42) ** 2 < 0.13 ? 'H' : (u + 0.22) ** 2 + (v + 0.34) ** 2 > 1.02 ? 'D' : 'X';
                else if (x > right - thick && x <= right && y < 0) row += 'S';
                else row += k <= 1 && x > right - thick && Math.abs(x - (right - thick / 2 + bow)) <= half ? 'S' : '.';
            }
            rows.push(row);
        }
        return {art: glyph(stage, rows, colors, edge), x: left + 1, head: up + 1, foot: Math.ceil(ry)};
    }

    TradeShow.add('melody', {
        title: 'Melody',
        cell: 4,
        length: 6500,
        rate: 60,

        load(stage) {
            const {W, H, home, foot, light, state, clamp} = stage;
            const paint = state.paint = light ? MORNING : NIGHT;
            // The keyboard: feet stand on the line home.y. Lines into the depth meet at the height `eye`.
            const depth = clamp(Math.round(H * 0.15), 22, 38), back = home.y - depth, front = Math.min(home.y + Math.round(H * 0.045), foot + 2), eye = home.y - depth * 4;
            const board = clamp(Math.round(H * 0.125), 18, 34), base = back - board;
            const size = (y) => (y - eye) / (home.y - eye);
            // As many keys as fit between the arms of the case, and the one of the new Pokémon in the middle
            const arm = W < 150 ? 0 : Math.round(W * 0.055), wish = clamp(W / 13, 17, 27) * size(front);
            const count = arm ? 2 * Math.round((W - 2 * arm) / wish / 2 - 0.5) + 1 : 15;
            let pitch = arm ? (W - 2 * arm) / count / size(front) : 17;
            // In a narrow window the keys get smaller until both fit on it completely.
            while (!arm && pitch > 12 && this.seats(stage, pitch).out > 0) pitch -= 0.5;
            Object.assign(state, {
                back, front, base, board, eye, size, arm, pitch, half: count / 2, middle: back + Math.round((front - back) * 0.6), lift: 4, face: clamp(Math.round(H * 0.05), 7, 13), deep: 3,
                gap: W < 150 ? 4 : 5, high: Math.round(Math.max(H * 0.175, 28)),  // The strings: how far apart, and the height of the middle one
                at: (key, y) => W / 2 + key * pitch * size(y),
            });
            this.colors(stage);
            this.compose(stage);
            this.strings(stage);
            this.town(stage);
            this.piano(stage);

            // The sky, and the one for the chord: over the roofs the color of the one runs into that of the other.
            state.sky = stage.sky(paint.sky, base);
            state.warm = stage.sky(paint.sky, base);
            const pen = stage.context(state.warm), tones = [[0.24, 0.6, (c) => blend(c, light ? WHITE : hex(paint.sky[4][1]), light ? 0.45 : 0.38)], [0.6, 0.94, (c) => blend(c, hex(paint.lamp[0]), light ? 0.4 : 0.22)]];
            for (const [from, to, tone] of tones) {
                const pair = state.own.map((c) => css(tone(c)));
                for (let y = Math.floor(from * base); y < base; y += 1) for (let x = 0; x < W; x += 1) {
                    if ((y / base - from) / (to - from) <= stage.dither(x, y)) continue;
                    pen.fillStyle = pair[(x / W - 0.5) * 1.6 + 0.5 > stage.dither(y + 1, x + 2) ? 1 : 0];
                    pen.fillRect(x, y, 1, 1);
                }
            }
            const stars = Array.from({length: light ? 0 : Math.round(W / 2)}, () => [Math.floor(stage.random() * W), Math.floor(stage.random() ** 1.4 * base * 0.6)]);
            for (const target of [state.sky, state.warm]) stars.forEach(([x, y], n) => stage.dot(x, y, paint.star[n % 4 ? 0 : 1], 1, 1, stage.context(target)));

            state.sparks = Array.from({length: Math.round(16 + W / 14)}, (_, i) => ({who: i % 2, x: stage.random() - 0.5, late: stage.random() * 250, high: 0.25 + stage.random() * 0.6, side: stage.random() * 6}));
        },

        play(stage, t) {
            const now = Math.round(t);
            this.scene(stage, now, 0);
            this.actors(stage, now);
        },
        still(stage) { this.rest(stage, 0); },
        rest(stage, t) {
            const {theirs, home} = stage, {to} = stage.state.answers.at(-1);
            this.scene(stage, LENGTH - 17 + t, t);
            this.shadow(stage, home.x, to.y, theirs.w * to.scale);
        },

        // ---------------- Before the first picture ----------------
        // Light in the colors of the two: a gray type gets more of its color, a dark one still shines at night,
        // and a pale one still shows in the morning.
        colors({state, mine, theirs, light, rgb, clamp}) {
            const {paint} = state;
            const own = state.own = [mine, theirs].map(({color}) => {
                let c = rgb(color);
                const most = Math.max(...c), strong = clamp(125 / (most - Math.min(...c) + 1), 1, 2.2);
                c = c.map((part) => clamp(Math.round(most - (most - part) * strong + (strong > 1.05 ? 24 : 0)), 0, 255));
                if (strong > 1.05 && c[0] >= c[2]) c = blend(c, [255, 160, 50], 0.35);
                const bright = (c[0] * 3 + c[1] * 6 + c[2]) / 10;
                if (!light && bright < 125) c = blend(c, WHITE, 0.22);
                if (light && bright > 180) c = blend(c, [120, 50, 40], 0.2);
                return c;
            });
            const apart = own[0].reduce((sum, part, i) => sum + Math.abs(part - own[1][i]), 0);
            if (apart < 70) own[1] = blend(own[1], light ? [60, 40, 110] : WHITE, 0.4);
            state.bright = own.map((c) => blend(c, WHITE, light ? 0.4 : 0.55));
            state.letters = own.map((c, who) => ({X: css(c), S: css(blend(c, WHITE, light ? 0 : 0.25)), H: css(state.bright[who]), D: css(blend(c, hex(paint.edge), 0.35)), o: paint.rim}));
        },

        // The keys on which both fit next to each other, with a little air between them, and how far they stick out
        seats({W, mine, theirs}, pitch) {
            const small = Math.min(1, (W - 8) / (mine.w + theirs.w + 4)), wide = [mine.w * small, theirs.w * small], apart = Math.max(2, Math.ceil(((wide[0] + wide[1]) / 2 + 3) / pitch));
            const all = [Math.floor(apart / 2), Math.ceil(apart / 2)].map((left) => ({small, L: -left, R: apart - left, out: Math.max(left * pitch + wide[0] / 2, (apart - left) * pitch + wide[1] / 2) + 2 - W / 2}));
            return all[0].out <= all[1].out ? all[0] : all[1];
        },

        // Who lands when on which key
        compose(stage) {
            const {W, H, home, state, mine, theirs} = stage, {pitch, half} = state, {small, L, R} = this.seats(stage, pitch);
            Object.assign(state, {small, L, R});
            // Before they meet, they stand one key further apart, if there is room for that. It starts a scale away.
            const [first, final] = [Math.max(Math.ceil((mine.w * small / 2 + 2 - W / 2) / pitch), Math.ceil(0.5 - half)), Math.min(Math.floor((W / 2 - 2 - theirs.w * small / 2) / pitch), Math.floor(half - 0.5))];
            const [A, B] = [Math.min(L, Math.max(L - 1, first)), Math.max(R, Math.min(R + 1, final))], S = Math.min(A, Math.max(A - 3, first));
            const [one, two] = [S + Math.round((A - S) / 3), S + Math.round(((A - S) * 2) / 3)];
            const high = Math.min(Math.floor(half), Math.floor(W / 2 / pitch - 0.4));
            // `step` is the place on the five lines, counted from the middle one.
            state.notes = [
                {t: 500, key: S, who: 0, step: -4, loud: 0.5}, {t: 1000, key: one, who: 0, step: -2, loud: 0.55}, {t: 1250, key: two, who: 0, step: -1, loud: 0.5}, {t: 1500, key: A, who: 0, step: 1, loud: 0.6},
                {t: ARRIVE, key: B, who: 1, step: 3, loud: 0.8}, {t: CALL, key: L, who: 0, step: 0, loud: 0.7, extra: true}, {t: ANSWER, key: R, who: 1, step: 1, loud: 0.7, extra: true},
                {t: CHORD, key: L, who: 0, step: -1, loud: 1, all: true}, {t: CHORD, key: R, who: 1, step: 2, loud: 1, all: true},
                {t: NOTE, key: high, who: 0, step: 2, loud: 0.7, self: true}, {t: LAST, key: 0, who: 1, step: -2, loud: 0.75, open: true},
            ];
            // In a narrow window there is no room for all of them on the strings. The chord is one place for two.
            let slot = -1;
            state.notes.forEach((note, i) => { note.slot = note.extra && W < 150 ? -1 : i === 8 ? slot : (slot += 1); });
            state.slots = slot + 1;
            state.stands = [
                [S, 0, -9999, 292], [S, 0, 500, 760], [one, 0, 1000, 1050], [two, 0, 1250, 1300], [A, 0, 1500, 2740], [L, 0, CALL, 3640], [L, 0, CHORD, 4250],
                [B, 1, ARRIVE, 3240], [R, 1, ANSWER, 3640], [R, 1, CHORD, 5640], [0, 1, LAST, Infinity],
            ].map(([key, who, from, to]) => ({key, who, from, to}));
            const on = (key, scale = small) => ({x: this.stand(stage, key), y: home.y, scale, key});
            state.hops = [
                {from: on(S), to: on(S), leave: 292, land: 500, high: H * 0.06}, {from: on(S), to: on(one), leave: 760, land: 1000, high: H * 0.09},
                {from: on(one), to: on(two), leave: 1050, land: 1250, high: H * 0.07}, {from: on(two), to: on(A), leave: 1300, land: 1500, high: H * 0.07},
                {from: on(A), to: on(L), leave: 2740, land: CALL, high: H * 0.08}, {from: on(L), to: on(L), leave: 3640, land: CHORD, high: H * 0.15},
            ];
            // Without a sprite it is a ball, which gets as small as the one that stands there in the end.
            state.answers = [
                {from: on(B), to: on(B), leave: ARRIVE, land: ARRIVE + TURN + 20, high: 0}, {from: on(B), to: on(R), leave: 3240, land: ANSWER, high: H * 0.08},
                {from: on(R), to: on(R), leave: 3640, land: CHORD, high: H * 0.15}, {from: on(R), to: on(0, theirs.isBall ? 0.5 : 1), leave: 5640, land: LAST, high: H * 0.13},
            ];
        },
        stand: ({W, home, state}, key) => W / 2 + key * state.pitch * state.size(home.y),

        // The five strings: out of the piano on the left, and in a long wave to the right edge. A list of points.
        strings(stage) {
            const {W, H, state, clamp, mine, lerp} = stage, {base, paint, letters, slots} = state;
            const {gap} = state, y = state.high, rise = base - y;
            const knots = [[0.1, base + 14], [0.075, base + 6], [Math.max(0.035, 10 / W), base - rise * 0.38], [Math.max(0.075, 13 / W), y + rise * 0.22], [0.2, y + gap * 0.5], [0.45, y + gap * 1.1], [0.72, y - gap * 0.3], [0.95, y - gap * 0.2], [1.1, y - gap * 1.5]].map(([x, down]) => [x * W, down]);
            const line = [];
            for (let i = 1; i < knots.length - 2; i += 1) {
                const [a, b, c, d] = knots.slice(i - 1, i + 3), steps = Math.ceil(Math.hypot(c[0] - b[0], c[1] - b[1]) * 1.9);
                for (let n = 0; n < steps; n += 1) {
                    const k = n / steps, curve = [0, 1].map((m) => 0.5 * (2 * b[m] + (c[m] - a[m]) * k + (2 * a[m] - 5 * b[m] + 4 * c[m] - d[m]) * k * k + (3 * b[m] - a[m] - 3 * c[m] + d[m]) * k ** 3));
                    line.push({x: curve[0], y: curve[1]});
                }
            }
            line.forEach((point, i) => {
                const [a, b] = [line[Math.max(0, i - 1)], line[Math.min(line.length - 1, i + 1)]], long = Math.hypot(b.x - a.x, b.y - a.y) || 1;
                Object.assign(point, {nx: -(b.y - a.y) / long, ny: (b.x - a.x) / long, wide: 0.42 + 0.58 * stage.ease.inOut(clamp((base - point.y) / (rise * 0.9)))});
            });
            state.line = line;
            const places = state.places = Array.from({length: slots}, (_, slot) => W * (0.215 + ((slot + 0.5) / slots) * 0.755));
            state.clef = {x: Math.round(W * 0.145 + 1), art: glyph(stage, CLEF, {X: paint.ink}, paint.rim)};
            const lit = {X: '#ffffff', S: '#ffffff', H: '#ffffff', o: paint.rim};
            state.heads = letters.map((colors, who) => HEADS[gap].map((rows) => [colors, {...lit, D: css(state.bright[who])}].map((tone, on) => glyph(stage, rows, tone, on && !stage.light ? css(state.own[who]) : paint.edge))));
            // Where the own one stands in them: on the lowest line, as large as it fits
            const x = places[slots - 2], feet = Math.round(this.string(state, x).y + gap * 2 + 1);
            const perch = state.perch = {x, y: feet, scale: Math.min(state.small * 0.85, (feet - 6) / mine.h, (2 * (W - x) - 4) / mine.w)};
            state.hops.push({from: state.hops[5].to, to: perch, leave: 4250, land: PERCH, high: H * 0.12}, {from: perch, to: perch, leave: 4850, land: WAVE, high: 5});
            // The large note is as high as the space above the lowest line, and gets smaller in 7 sizes.
            const most = clamp((feet - 12) / 19, 1.2, 2.2);
            state.sizes = letters.map((colors) => Array.from({length: 7}, (_, i) => eighth(stage, lerp(1, most, i / 6), colors, paint.edge)));
            // The way of the other one while it is that note: in from the right, once off the lowest line, and down
            const far = Math.min(W * 0.88, W - 12 * most);
            state.trip = [{x: W + 12 * most, y: this.string(state, W).y + gap * 2 - 4, t: 1420}, {x: far, y: this.string(state, far).y + gap * 2, t: BOUNCE}, {x: this.stand(stage, state.answers[0].from.key), y: stage.home.y - state.deep, t: ARRIVE}];
            // What makes the strings swing: where, when, how much and how wide
            state.plucks = [
                ...state.notes.filter(({self, slot}) => !self && slot >= 0).map(({slot, t, all}) => ({x: places[slot], t: t + FLY, much: all ? 1.6 : 1.3, wide: W * 0.13})),
                {x: far, t: BOUNCE, much: 3.6, wide: W * 0.3}, {x: W * 0.55, t: CHORD + 40, much: 2.6, wide: W * 0.9},
                {x, t: PERCH, much: 2.6, wide: W * 0.3}, {x, t: WAVE, much: 1.4, wide: W * 0.2}, {x, t: NOTE, much: 2.6, wide: W * 0.4},
            ];
        },
        // The point of the strings above x
        string({line}, x) {
            let best = line.length - 1;
            for (let i = line.length - 1; i > 0 && line[i].x > x; i -= 1) best = i;
            return line[best];
        },

        // The city. Its windows are kept in columns, because the music climbs in them.
        town(stage) {
            const {W, state, random} = stage, {paint, base, notes, pitch} = state;
            const art = state.city = stage.canvas(W, base), g = stage.context(art);
            const box = (x, y, w, h, color) => { g.fillStyle = color; g.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); };
            const most = base - state.high - state.gap * 2 - 4, [body, lit, dark, pane] = paint.near;
            for (let x = -4; x < W;) {  // Far away: only shapes, with a few lights
                const w = 7 + Math.floor(random() * 9), h = Math.round(most * (0.6 + 0.3 * random() + 0.1 * Math.sin(x / W * 9)));
                box(x, base - h, w, h, paint.far[0]);
                box(x, base - h, 1, h, paint.far[1]);
                box(x, base - h, w, 1, paint.far[1]);
                if (random() < 0.3) box(x + w / 2, base - h - 5, 1, 5, paint.far[0]);
                for (let i = 0; i < 7; i += 1) box(x + 2 + Math.floor(random() * (w - 4)), base - h + 3 + Math.floor(random() * h * 0.7), 1, 1, paint.far[2]);
                x += w + Math.floor(random() * 2);
            }
            state.columns = [];
            state.masts = [];
            let [kind, tall] = [Math.floor(random() * 5), false];
            for (let x = -3 - Math.floor(random() * 6); x < W;) {
                const across = 3 + Math.floor(random() * 3), w = across * 4 + 3, side = Math.abs((x + w / 2) / W * 2 - 1);
                const rows = Math.max(2, Math.round((most * (0.26 + 0.3 * side ** 1.5 + (tall = !tall) * 0.16 + 0.22 * random())) / 5)), h = rows * 5 + 4, top = base - h, middle = x + Math.floor(w / 2);
                kind = (kind + 1 + Math.floor(random() * 3)) % 5;
                const part = (left, y, wide, high) => { box(left, y, wide, high, body); box(left, y, 1, high, lit); box(left, y, wide, 1, lit); box(left + wide - 2, y + 1, 2, high - 1, dark); };
                if (kind === 0) {  // Steps and a needle
                    box(middle, top - 17, 1, 8, lit);
                    part(middle - 1, top - 10, 3, 4);
                    part(x + 5, top - 7, w - 10, 4);
                    part(x + 2, top - 4, w - 4, 4);
                } else if (kind === 1) {  // A water tank on legs
                    const left = x + 2 + Math.floor(random() * (w - 11));
                    [0, 3, 6].forEach((leg) => box(left + leg, top - 3, 1, 3, dark));
                    part(left, top - 8, 7, 5);
                    box(left + 1, top - 9, 5, 1, lit);
                    box(left + 2, top - 10, 3, 1, lit);
                } else if (kind === 2) {  // A mast with a red light
                    box(middle, top - 13, 1, 13, dark);
                    box(middle - 1, top - 5, 3, 5, dark);
                    [[4, 7], [3, 9], [2, 11]].forEach(([wide, up]) => box(middle - wide + 1, top - up, wide * 2 - 1, 1, dark));
                    state.masts.push({x: middle, y: top - 14, late: random() * 3000});
                } else if (kind === 3) {  // A dome
                    const wide = Math.min(6, Math.floor(w / 2) - 2);
                    for (let y = 0; y <= wide; y += 1) { const r = Math.round(Math.sqrt(wide * wide - y * y)); box(middle - r, top - y, r * 2 + 1, 1, body); box(middle - r, top - y, Math.max(1, Math.round(r / 3)), 1, lit); box(middle + Math.ceil(r / 2), top - y, Math.floor(r / 2) + 1, 1, dark); }
                    box(middle, top - wide - 4, 1, 4, lit);
                } else part(x + 2, top - 3, Math.floor(w / 2), 3);
                part(x, top, w, h);
                box(x - 1, top, w + 2, 2, lit);
                box(x - 1, top + 2, w + 2, 1, dark);
                for (let c = 0; c < across; c += 1) {
                    const left = x + 2 + c * 4, column = {x: left, uneven: 0.72 + 0.28 * random(), pick: random(), panes: []};
                    for (let r = 0; r < rows; r += 1) {
                        const y = base - 5 - r * 5, near = notes.filter((note) => !note.all && Math.abs(this.stand(stage, note.key) - left) < pitch);
                        box(left, y, 2, 3, pane);
                        // Some people wake up from a single note, more of them from the chord, and stay up to listen.
                        // Behind the strings it stays dark, or they could not be seen.
                        const wakes = left < W * 0.1 ? Infinity : random() < 0.06 ? -1 : near.length && random() < 0.3 ? near[Math.floor(random() * near.length)].t + 300 : random() < 0.42 ? CHORD + 500 + random() * 1500 : Infinity;
                        column.panes.push({y, wakes, warm: paint.lamp[random() < 0.7 ? 0 : 1], nap: random() < 0.22 ? 1500 + random() * 22000 : 0});
                    }
                    state.columns.push(column);
                }
                x += w + Math.floor(random() * 3);
            }
        },

        // What never changes of the piano: the fallboard, its two arms, and the case under the keys
        piano(stage) {
            const {W, H, home, state, dither} = stage, {paint, base, back, front, face, board, arm, half, pitch, size, eye} = state;
            const art = state.wood = stage.canvas(W, H), g = stage.context(art), [body, soft, light, glint, dark] = paint.lacquer, [gold, shine] = paint.gold;
            const box = (x, y, w, h, color) => { g.fillStyle = color; g.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); };
            // The fallboard: a rounded edge, and polish in which the sky lies
            box(0, base, W, board, body);
            box(0, base, W, 1, glint);
            box(0, base + 1, W, 1, light);
            box(0, base + 2, W, 1, soft);
            box(0, base + 3, W, 1, dark);
            for (let y = base + 4; y < back - 3; y += 1) for (let x = 0; x < W; x += 1) if ((1 - (y - base - 4) / (board * 0.62)) * 0.85 > dither(x, y)) box(x, y, 1, 1, soft);
            // An inlay of gold, with stepped corners
            const [left, right, up, down] = [W / 2 - half * pitch * size(back) + 6, W / 2 + half * pitch * size(back) - 6, base + 6, back - 7];
            box(left + 3, up, right - left - 6, 1, gold);
            box(left + 3, down, right - left - 6, 1, gold);
            for (const [x, way] of [[left, 1], [right - 1, -1]]) {
                box(x, up + 3, 1, down - up - 5, gold);
                for (const y of [up, down]) { const to = y === up ? 1 : -1; box(way > 0 ? x : x - 2, y + to * 2, 3, 1, gold); box(x + way * 2, y + to, 1, 1, gold); box(x + way * 2, y, 1, 1, shine); }
            }
            box(0, back - 3, W, 1, dark);
            box(0, back - 2, W, 2, paint.felt[0]);
            box(0, back - 1, W, 1, paint.felt[1]);
            // The case under the keys: the shadow of the keys, a round rail with a line of gold, and the wood below
            const under = front + face + 1;
            box(0, under, W, H - under, body);
            box(0, under, W, 2, dark);
            box(0, under + 2, W, 1, glint);
            box(0, under + 3, W, 1, light);
            box(0, under + 4, W, 2, soft);
            box(0, under + 8, W, 1, gold);
            box(0, under + 9, W, 1, dark);
            for (let y = under + 11; y < H; y += 1) for (let x = 0; x < W; x += 1) if ((y - under - 10) / 26 > dither(x, y)) box(x, y, 1, 1, dark);
            if (!arm) return;
            // The arms on both sides, as walls that come toward the viewer
            const tall = (board - 3) / size(back), inner = Math.ceil(half * pitch * size(back)), end = half * pitch * size(front);
            for (let i = Math.floor(end * 0.5); i <= W / 2 + 1; i += 1) {
                if (i < inner) continue;
                const s = Math.min(i / (half * pitch), size(front)), floor = eye + s * (home.y - eye), top = Math.round(floor - tall * s), outer = i >= end;
                for (const x of [Math.floor(W / 2) - i, Math.ceil(W / 2) + i - 1]) {
                    const far = x < W / 2;
                    for (let y = base + 2; y < top; y += 1) {  // The polish on top runs into the depth, like the keys.
                        const beside = i / (pitch * (y - eye) / (home.y - eye - tall)) - half;
                        box(x, y, 1, 1, (beside > 1 && beside < 1.5) || (beside > 1.7 && beside < 1.85) ? light : soft);
                    }
                    box(x, base + 2, 1, 1, glint);
                    box(x, top, 1, 1, glint);
                    if (outer) {
                        box(x, top + 1, 1, H - top, body);
                        box(x, top + 1, 1, 2, light);
                        if (i - end < 1.5) box(x, top + 1, 1, H - top, far ? light : glint);
                        else if (i - end > 3 && i - end < 4) box(x, top + 7, 1, H - top, gold);
                    } else {
                        box(x, top + 1, 1, floor - top, dark);
                        for (let y = Math.round(floor) - 7; y < floor; y += 1) if ((1 - (floor - y) / 8) * 0.8 > dither(x, y)) box(x, y, 1, 1, light);  // The keys lie in its polish.
                    }
                }
            }
        },

        // ---------------- Where everything is at a time ----------------
        // The two are close to each other, and the sky and the city listen: in two steps they get darker.
        dim: (t) => (t < ARRIVE + 320 || t >= CHORD ? 0 : t < ARRIVE + 460 ? 1 : 2),

        // How far a key is down, from 0 to 1, and a little above 0 when it swings back
        dip({state}, key, t, quiet) {
            let down = 0;
            for (const {key: at, from, to} of state.stands) {
                if (at !== key || t < from) continue;
                const [since, gone] = [t - from, t - to];
                const value = gone <= 0 ? (since < 40 ? 0.65 : since < 90 ? 1.3 : 1) : Math.exp(-gone / 110) * Math.cos(gone / 60);
                if (Math.abs(value) > Math.abs(down)) down = value;
            }
            for (const note of state.notes) {  // The wave of the chord runs out over the keys.
                const far = Math.abs(key - note.key), since = t - note.t - far * 55;
                if (note.all && far && since > 0 && since < 240) down = Math.max(down, Math.sin((since / 240) * Math.PI) * 0.9);
            }
            if (key) for (const note of quiet) if (note.key === key && note.since < 450) down = Math.max(down, note.since < 330 ? 0.7 : 0.35);
            return down;
        },

        // How much a key shines, and in whose color
        glow({state}, key, t, quiet) {
            let [most, who] = [0, 0];
            const take = (value, whose) => { if (value > most) [most, who] = [value, whose]; };
            for (const stand of state.stands) {
                const near = Math.abs(stand.key - key);
                if (near > 1 || t < stand.from) continue;
                const held = 0.72 + 0.28 * Math.exp(-(t - stand.from) / 300);
                take((t <= stand.to ? held : held * Math.max(0, 1 - (t - stand.to) / 500)) * (near ? 0.18 : 1), stand.who);
            }
            if (t > CHORD) {  // Both colors run over all keys, side by side.
                const far = Math.max(state.L - key, key - state.R, 0), one = key < (state.L + state.R) / 2 ? 0 : 1;
                take(ring(t - CHORD - far * 55, 800) * 0.8, far % 2 ? 1 - one : one);
            }
            for (const note of quiet) if (note.key === key) take(Math.max(0, 1 - note.since / 1100) * 0.6, note.who);
            return [most, who];
        },

        // In `rest` the song plays again by itself, slowly, for ever.
        quiet({state}, t) {
            const step = 800, round = (state.slots + 5) * step;
            return t < 1200 ? [] : state.notes.filter(({slot}) => slot >= 0).map((note) => ({...note, since: (t - 1200) % round - Math.max(0, note.slot) * step})).filter(({since}) => since >= 0 && since < 1600);
        },

        // ---------------- The picture ----------------
        scene(stage, t, after) {
            const {g, state} = stage, quiet = this.quiet(stage, after);
            g.drawImage(state.sky, 0, 0);
            const warm = Math.round(Math.max(ring(t - CHORD - 60, 1500), 0.35 * ring(t - LAST, 900)) * 12) / 12;
            if (warm) {
                g.globalAlpha = warm;
                g.drawImage(state.warm, 0, 0);
                g.globalAlpha = 1;
            }
            this.city(stage, t, after, quiet);
            const dim = this.dim(t);
            if (dim) {
                g.globalCompositeOperation = 'multiply';
                stage.dot(0, 0, state.paint.dim[dim - 1], stage.W, state.base);
                g.globalCompositeOperation = 'source-over';
            }
            const beams = this.beams(stage, t, after, quiet);
            this.light(stage, beams, 0, state.base);
            this.song(stage, t, quiet);
            g.drawImage(state.wood, 0, 0);
            this.light(stage, beams, state.base, state.back);
            this.keys(stage, t, quiet);
            this.rings(stage, t);
            this.sparks(stage, t);
        },

        // ---------------- The light that stands on the keys ----------------
        // Every key that is played sends up a column of light, as high as it is loud. While one of them stands on
        // a key and the two listen to each other, its column stays, and so does the one of the last key.
        beams(stage, t, after, quiet) {
            const {state, span, ease} = stage, {notes, stands, L, R, half} = state, all = new Map();
            const take = (key, who, high) => { if (high > (all.get(key)?.high || 0.03)) all.set(key, {key, who, high}); };
            const shot = (since, long) => (since < 0 ? 0 : since < 110 ? ease.out(since / 110) : Math.max(0, 1 - (since - 110) / long) ** 1.5);
            for (const note of notes) if (!note.self && !note.all) take(note.key, note.who, shot(t - note.t, 520) * note.loud * 0.8);
            for (const {key, who, from, to} of stands) {
                const calm = from >= ARRIVE && to <= CHORD ? 0.62 : key === 0 && to === Infinity ? 0.5 + Math.sin(after / 1900) * 0.03 : from === 1500 ? 0.62 * span(t, ARRIVE + 320, ARRIVE + 460) : 0;
                if (t >= from) take(key, who, calm * span(t, from, from + 90) * (t < to ? 1 : 1 - span(t, to, to + 260)));
            }
            // The chord: all of them, from the middle outward
            for (let key = -Math.floor(half); t >= CHORD && key <= half; key += 1) {
                const far = Math.max(L - key, key - R, 0), first = key < (L + R) / 2 ? 0 : 1;
                take(key, far % 2 ? 1 - first : first, shot(t - CHORD - far * 45, 900) * (0.9 - 0.13 * ((Math.abs(key) * 3) % 4)));
            }
            for (const note of quiet) take(note.key, note.who, shot(note.since, 900) * 0.26);
            return [...all.values()];
        },
        // Each is a cone in steps, out of the piano behind its key: wider toward the top, and paler.
        light(stage, beams, from, to) {
            const {g, W, state, light, clamp} = stage, {pitch, own, back, half: keys, size} = state;
            if (!light) g.globalCompositeOperation = 'screen';
            const pure = (c) => c.map((part) => Math.max(0, Math.round(255 * (1 - (1 - part / Math.max(...c)) * 1.35))));  // On the blue of the night, a dull color would get gray.
            for (const {key, who, high} of beams) {
                const x = Math.round(this.stand(stage, key)), tall = Math.round(high * back);
                if (from && Math.abs(x - W / 2) > keys * pitch * size(back) - pitch * 0.4) continue;  // The arms of the piano are in front of it.
                for (const [wide, color, much] of [[0.42, light ? blend(own[who], WHITE, 0.72) : pure(own[who]), 1], [0.2, light ? [255, 253, 240] : blend(pure(own[who]), WHITE, 0.35), 0.7]]) {
                    g.fillStyle = css(color);
                    for (let n = 0; n < tall; n += 6) {
                        const [upper, lower, half] = [Math.max(from, back - 3 - Math.min(n + 6, tall)), Math.min(to, back - 3 - n), Math.round(pitch * wide + (n / 6) * (wide > 0.3 ? 1 : 0.5))];
                        g.globalAlpha = [0.5, 0.42, 0.32, 0.2, 0.1][Math.floor((n / tall) * 5)] * much * clamp(high * 3);
                        if (lower > upper) g.fillRect(x - half, upper, half * 2, lower - upper);
                    }
                }
            }
            g.globalAlpha = 1;
            g.globalCompositeOperation = 'source-over';
        },

        // ---------------- The city and the song ----------------
        // Every column of windows shows how loud it is near its key, from the bottom up, and in whose color.
        city(stage, t, after, quiet) {
            const {W, g, state} = stage, {own, bright, notes, pitch, columns, masts, paint} = state;
            g.drawImage(state.city, 0, 0);
            const tones = own.map((c, who) => [css(c), css(blend(c, bright[who], 0.5)), css(bright[who])]);
            const sounds = [...notes.map((note) => ({...note, since: t - note.t})), ...quiet.map((note) => ({...note, loud: 0.5, all: false}))].filter(({since}) => since > 0 && since < 2400).map((note) => ({...note, x: this.stand(stage, note.key)}));
            for (const column of columns) {
                let [most, who] = [0, 0];
                for (const {x, since, loud, all, who: whose} of sounds) {
                    const far = Math.abs(column.x + 1 - x);
                    // Between the two, and beyond them, their colors run into each other.
                    const near = all ? (whose ? column.pick > 0.5 + (x - column.x) / W * 1.3 : column.pick <= 0.5 + (x - column.x) / W * 1.3 + 0.1) : Math.exp(-((far / pitch) ** 2));
                    const value = near * loud * column.uneven * ring(since - (all ? (far / W) * 800 : far * 3), all ? 1500 : 900);
                    if (value > most) [most, who] = [value, whose];
                }
                const full = most * (column.panes.length + 0.4);
                column.panes.forEach((pane, r) => {
                    let color = '';
                    if (r < Math.round(full)) color = tones[who][r > full - 1.6 ? 2 : r > full - 2.8 ? 1 : 0];
                    else {
                        const nap = pane.nap && after && (after + 26000 - pane.nap) % 26000 < 6000 && after > pane.nap;
                        if ((t >= pane.wakes) !== Boolean(nap)) color = pane.warm;
                    }
                    if (color) { g.fillStyle = color; g.fillRect(column.x, pane.y, 2, 3); }
                });
            }
            for (const mast of masts) if ((t + mast.late) % 3000 < 1300) { g.fillStyle = paint.mast; g.fillRect(mast.x, mast.y, 1, 2); }
        },

        // How far a point of the strings is from its place, to its own side
        swing({state, W, ease, span}, point, t) {
            let sum = Math.sin((point.x / W) * 6 + t / 1300) * 0.9 * point.wide;
            for (const {x, t: from, much, wide} of state.plucks) {
                const since = t - from, near = 1 - Math.abs(point.x - x) / wide;
                if (since > 0 && since < 900 && near > 0) sum += Math.sin(since / 30) * Math.exp(-since / 210) * much * near;
            }
            // They bend under the weight of the own one.
            const {perch} = state, near = 1 - Math.abs(point.x - perch.x) / (W * 0.16);
            if (near > 0 && t > PERCH && t < NOTE) sum += 3 * (near * near * (3 - 2 * near)) * ease.back(span(t, PERCH, PERCH + 160)) * (1 - span(t, NOTE - 80, NOTE));
            return sum;
        },
        // A place in the strings: the x of a point, and how many steps above the middle line
        place(stage, x, step, t) {
            const {state} = stage, point = this.string(state, x);
            return {x: Math.round(x), y: Math.round(point.y + this.swing(stage, point, t) - (step * state.gap) / 2)};
        },

        song(stage, t, quiet) {
            const {g, state, ease, lerp, span} = stage, {line, gap, paint, notes, places, own, bright, clef, heads} = state;
            const until = Math.round(line.length * ease.out(span(t, 500, 1450)));
            if (!until) return;
            const moved = [];
            for (let i = 0; i < until; i += 1) moved.push(this.swing(stage, line[i], t));
            g.fillStyle = paint.string;
            g.beginPath();
            for (let string = -2; string <= 2; string += 1) {
                let last = -1;
                for (let i = 0; i < until; i += 1) {
                    const {x, y, nx, ny, wide} = line[i], off = string * gap * wide + moved[i], [px, py] = [Math.round(x + nx * off), Math.round(y + ny * off)];
                    if (py * 9999 + px !== last) g.rect(px, py, 1, 1);
                    last = py * 9999 + px;
                }
            }
            g.fill();
            if (until < line.length) for (let string = -2; string <= 2; string += 1) {  // Their bright ends, on the way
                const {x, y, nx, ny, wide} = line[until - 1], off = string * gap * wide;
                stage.dot(x + nx * off - 1, y + ny * off, '#ffffff', 3, 1);
            }
            const shown = Math.round(clef.art.height * span(t, 800, 1100));
            if (shown) {
                const {y} = this.place(stage, clef.x, 0, t);
                g.drawImage(clef.art, 0, 0, clef.art.width, shown, clef.x - 5, y + gap - 18, clef.art.width, shown);
            }
            const spots = notes.map(({slot, step}) => this.place(stage, places[Math.max(0, slot)], step, t)), there = (i) => notes[i].slot >= 0 && t >= notes[i].t + FLY;
            // Stems. The second and the third note are tied by a beam, as they are twice as fast.
            const reach = gap * 3 + 1, stem = (x, from, to) => stage.dot(x, Math.min(from, to), paint.ink, 1, Math.abs(to - from) + 1), side = Math.ceil(gap / 2);
            [0, 3, 5, 10].forEach((i) => { if (there(i)) stem(spots[i].x + side, spots[i].y - 1, spots[i].y - reach); });
            [4, 6].forEach((i) => { if (there(i)) stem(spots[i].x - side, spots[i].y + 1, spots[i].y + reach); });
            if (there(7)) stem(spots[7].x + side, spots[7].y - 1, spots[8].y - reach + 2);
            if (there(1)) stem(spots[1].x + side, spots[1].y - 1, spots[1].y - reach);
            if (there(2)) {
                const [a, b] = [spots[1], spots[2]];
                stem(b.x + side, b.y - 1, b.y - reach);
                for (let x = a.x; x <= b.x; x += 1) stage.dot(x + side, lerp(a.y, b.y, (x - a.x) / (b.x - a.x)) - reach, paint.ink, 1, 2);
            }
            notes.forEach((note, i) => {
                if (note.self) return void this.self(stage, t, spots[i], quiet.some((one) => one.self && one.since < 420));
                if (t < note.t || note.slot < 0) return;
                const {x, y} = spots[i], since = t - note.t, played = quiet.some((one) => one.slot === note.slot && one.since < 420);
                if (since < FLY) {  // On its way up from the key
                    const from = [this.stand(stage, note.key), state.base - 2];
                    for (let n = 4; n >= 0; n -= 1) {
                        const k = ease.inOut(Math.max(0, since / FLY - n * 0.07));
                        stage.dot(lerp(from[0], x, k), lerp(from[1], y, k) - Math.sin(k * Math.PI) * 6, css(n ? own[note.who] : bright[note.who]), n < 1 ? 3 : n < 3 ? 2 : 1);
                    }
                    return;
                }
                const art = heads[note.who][note.open ? 1 : 0][played || since < FLY + 260 ? 1 : 0];
                g.drawImage(art, x - Math.floor(art.width / 2), y - Math.floor(art.height / 2));
            });
        },

        // Where the line is that turns the one into the other, from the feet up. `part` is from 0 to 1.
        line: (foot, high, part) => Math.round(foot + 3 - (high + 11) * part),

        // A large note with its foot at x, foot. It can be pressed, lean over, and show only what is above
        // (`side` 1) or below (-1) of a line.
        note(stage, {art, x: middle, head, foot: below}, x, foot, {wide = 1, high = 1, lean = 0, line = 0, side = 0} = {}) {
            const rows = Math.round(art.height * high), across = Math.round(art.width * wide), left = Math.round(x - middle * wide), last = Math.round(foot) - Math.round((head + below + 2) * high);
            for (let row = 0; row < rows; row += 1) {
                const y = last + row;
                if (side && (y - line) * side >= 0) continue;
                stage.g.drawImage(art, 0, Math.floor((row + 0.5) / high), art.width, 1, left + Math.round((lean * (rows - row)) / rows), y, across, 1);
            }
        },
        pick: ({state, clamp}, who, k) => state.sizes[who][Math.round(clamp(k) * 6)],

        // The note that the own one becomes. It is the largest, and it glitters for ever.
        self(stage, t, {x, y}, played) {
            const {state, ease, lerp, span, dot, mine} = stage, {perch} = state, since = t - NOTE;
            if (since < -TURN) return;
            const large = Math.min(1, Math.max(0.25, ((perch.scale * mine.h) / 19 - 1) / 1.2)), foot = perch.y + this.swing(stage, this.string(state, x), t);
            if (since < 0) return void this.note(stage, this.pick(stage, 0, large), x, foot, {line: this.line(foot, perch.scale * mine.h, 1 + since / TURN), side: -1});
            // It sounds once, and then it is as large as its place on the lines.
            const settle = ease.inOut(span(since, 130, 420)), now = this.pick(stage, 0, large * (1 - settle)), give = since < 260 ? Math.cos((since / 260) * Math.PI * 1.5) * (1 - since / 260) * 0.16 : 0;
            const at = lerp(foot, y + now.foot, settle) - (played ? 1 : 0), color = css(state.bright[0]);
            if (since < 360) {  // Rays while it begins to sound, and later small sparkles, one after the other
                const far = 13 + ease.out(since / 360) * 10, long = since < 200 ? 4 : 2;
                for (let i = 0; i < 12; i += 1) for (let n = 0; n < long; n += 1) dot(x + 1 + Math.cos((i * Math.PI) / 6) * (far + n), at - 9 + Math.sin((i * Math.PI) / 6) * (far + n), i % 2 ? color : '#ffffff');
            }
            this.note(stage, now, x, at, {wide: 1 + give, high: 1 - give});
            [[-8, -8], [12, -3], [-6, 7], [9, -15]].forEach(([dx, dy], i) => {
                const part = ((since - 500 - i * 700) % 2800) / 700;
                if (since < 500 + i * 700 || part > 1) return;
                const arm = part < 0.25 || part > 0.75 ? 0 : part < 0.4 || part > 0.6 ? 1 : 2;
                dot(x + dx - arm, y + dy, color, arm * 2 + 1, 1);
                dot(x + dx, y + dy - arm, color, 1, arm * 2 + 1);
                dot(x + dx, y + dy, '#ffffff');
            });
        },

        keys(stage, t, quiet) {
            const {W, g, state} = stage;
            const {paint, back, front, face, half, own, deep, middle, lift, at} = state;
            const end = Math.floor(half), length = front - back, glows = [];
            const [white, faces] = [paint.white.map(hex), paint.face.map(hex)];
            for (let key = -end; key <= end; key += 1) {
                const down = Math.round(this.dip(stage, key, t, quiet) * deep), [shine, who] = this.glow(stage, key, t, quiet);
                glows.push([shine, who]);
                const tone = (color, amount = 1) => css(shine > 0.02 ? blend(color, own[who], (Math.round(shine * 12) / 12) * 0.8 * amount) : color);
                const colors = white.map((color) => tone(color)), [lip, body, under] = faces.map((color, i) => tone(color, i ? 0.85 : 0.35)), [wall, glint] = [tone(hex(paint.wall)), tone(hex(paint.shine), 0.45)];
                for (let y = back; y <= front + down; y += 1) {
                    const along = (y - back) / length, [x, to] = [-0.5, 0.5].map((half) => Math.round(at(key + half, Math.min(y, front))) + (half < 0 ? 1 : 0));
                    g.fillStyle = paint.gap;
                    g.fillRect(x - 1, y, to - x + 2, 1);
                    g.fillStyle = colors[along < 0.1 ? 0 : along < 0.2 ? 1 : along < 0.5 ? 2 : along < 0.8 ? 3 : 4];
                    g.fillRect(x, y, to - x, 1);
                    // The light is on its left edge. A key that is down lies between the walls of the others.
                    const low = down > 0 && along > 0.25;
                    g.fillStyle = low ? wall : glint;
                    g.fillRect(x, y, low && down > 1 && along > 0.6 ? 2 : 1, 1);
                    if (low) g.fillRect(to - 1, y, 1, 1);
                }
                const [x, to] = [Math.round(at(key - 0.5, front)) + 1, Math.round(at(key + 0.5, front))], top = front + 1 + down;
                const fill = (color, y, high) => { g.fillStyle = color; g.fillRect(x, y, to - x, high); };
                fill(body, top, front + face - top + 1);
                fill(lip, top, 1);
                fill(under, front + face - 1, 2);
                g.fillStyle = under;
                g.fillRect(to - 1, top + 1, 1, front + face - top);
                g.fillStyle = paint.gap;
                g.fillRect(x - 1, front, 1, face + 1);
                if (shine < 0.1) continue;
                // Its light on the rail in front of it
                g.globalAlpha = Math.min(0.55, shine * 0.6);
                g.fillStyle = css(own[who]);
                for (let i = 0; i < 3; i += 1) g.fillRect(x + i * 2, front + face + 3 + i, to - x - i * 4, 1);
                g.globalAlpha = 1;
            }
            // The black keys: not between E and F, and not between B and C
            for (let key = -end; key < end; key += 1) {
                if (![0, 1, 3, 4, 5].includes(((key % 7) + 7) % 7) || at(key, back) > W || at(key + 1, back) < 0) continue;
                const [one, two] = [glows[key + end], glows[key + end + 1]], [shine, who] = one[0] > two[0] ? one : two;
                const [top, side, glint, dark] = paint.black.map((color, i) => css(blend(hex(color), own[who], shine * [0.15, 0.4, 0.5, 0.1][i]))), cast = css(blend(hex(paint.cast), own[who], shine * 0.6));
                for (let y = back; y <= middle + 1; y += 1) {
                    const [x, to] = [Math.round(at(key + 0.22, y)), Math.round(at(key + 0.78, y))];
                    g.fillStyle = cast;
                    g.fillRect(x + 2, y, to - x + 1, 1);
                    g.fillStyle = dark;
                    if (y <= middle) g.fillRect(x, y, to - x, 1);
                }
                for (let y = back; y <= middle; y += 1) {
                    const [x, to] = [Math.round(at(key + 0.24, y)), Math.round(at(key + 0.76, y))];
                    if (y - lift < back) continue;
                    g.fillStyle = top;
                    g.fillRect(x, y - lift, to - x, 1);
                    g.fillStyle = side;
                    g.fillRect(x, y - lift, 1, 1);
                    g.fillStyle = glint;
                    if (y > back + lift + 1 && y < middle - 2) g.fillRect(x + 2, y - lift, 1, 1);
                }
                const [x, to] = [Math.round(at(key + 0.24, middle)), Math.round(at(key + 0.76, middle))];
                [[side, 1, lift], [glint, 1, 1], [dark, lift, 1]].forEach(([color, y, high]) => { g.fillStyle = color; g.fillRect(x, middle - lift + y, to - x, high); });
            }
        },

        // A ring of light over the keys for every landing
        rings(stage, t) {
            const {g, home, state, ease} = stage, {back, front, pitch, half} = state;
            for (const note of state.notes) {
                const since = t - note.t, long = note.all ? 800 : 450;
                if (note.self || since < 0 || since >= long) continue;
                const part = since / long, wide = pitch * (0.5 + ease.out(part) * (note.all ? 4 : 1.1)), x = this.stand(stage, note.key), count = Math.round(wide * 5);
                g.fillStyle = css(state.bright[note.who]);
                for (let i = 0; i < count; i += 1) {
                    const angle = (i / count) * Math.PI * 2, [px, py] = [Math.round(x + Math.cos(angle) * wide), Math.round(home.y + Math.sin(angle) * wide * 0.27)];
                    if (py > back + 2 && py < front && Math.abs(px - stage.W / 2) < half * pitch * state.size(py) && (part < 0.4 || 1.5 - part * 1.4 > stage.dither(px, py))) g.fillRect(px, py, part < 0.3 ? 2 : 1, 1);
                }
            }
        },

        // Out of the chord sparks fly up. Later a few rise from the last key, slowly and for ever.
        sparks(stage, t) {
            const {H, state, home} = stage, {bright, own, pitch, back} = state;
            state.sparks.forEach((spark, i) => {
                const since = t - CHORD - spark.late, part = since / 1300;
                if (part > 0 && part < 1) {
                    const x = this.stand(stage, spark.who ? state.R : state.L) + spark.x * pitch * (1.4 + part * 3.4) + Math.sin(since / 200 + spark.side) * 2, y = back - (1 - (1 - part) ** 2) * spark.high * H * 0.62;
                    stage.dot(x, y, css(part < 0.6 ? bright[spark.who] : own[spark.who]), part < 0.45 ? 2 : 1);
                }
                const age = (t - LAST - 300) / 4200 - i / 6, slow = age % 1;
                if (i < 6 && age > 0 && slow < 0.85) stage.dot(home.x + spark.x * pitch * 2.4 + Math.sin(t / 700 + spark.side) * 2, back - 2 - slow * H * 0.24, css(slow < 0.5 ? bright[1] : own[1]), slow < 0.25 ? 2 : 1);
            });
        },

        // ---------------- The two ----------------
        actors(stage, t) {
            const {hops, answers} = stage.state, own = () => { if (t < NOTE) this.actor(stage, t, 0, hops, t < WAVE - 75); };
            if (t > PERCH) own();  // Whoever changes comes first, as the line that wipes over it would also wipe over the other.
            if (t >= ARRIVE) this.actor(stage, t, 1, answers, t > 4400 && t < 5560);
            this.traveller(stage, t);
            if (t <= PERCH) own();
        },

        // Along a list of hops. `right` is the way it looks: pictures look to the left.
        actor(stage, t, who, hops, right) {
            const {home, state, ease, lerp, clamp, span, H} = stage, mon = who ? stage.theirs : stage.mine, {deep} = state;
            const last = hops.reduce((found, hop) => (t >= hop.leave ? hop : found), null), next = hops[last ? hops.indexOf(last) + 1 : 0];
            let {x, y, scale, key} = last ? last.to : next.from, [up, wide, high] = [0, 1, 1];
            if (last && t < last.land) {
                const part = span(t, last.leave, last.land), speed = Math.abs(1 - part * 2);
                [x, y, scale] = [lerp(last.from.x, last.to.x, part), lerp(last.from.y, last.to.y, part), lerp(last.from.scale, last.to.scale, part)];
                up = last.high * 4 * part * (1 - part);
                [wide, high] = [1 - speed * 0.06, 1 + speed * 0.08];
            } else if (last) {
                const since = t - last.land, heavy = last.high > H * 0.12 ? 1.3 : 1, give = since < 200 ? Math.cos((since / 200) * Math.PI * 1.5) * (1 - since / 320) : 0;
                [wide, high] = [1 + give * 0.12 * heavy, 1 - give * 0.15 * heavy];
            }
            if (next && t < next.leave) {  // It bends its knees before it jumps.
                const bend = ease.inOut(span(t, next.leave - 120, next.leave));
                [wide, high] = [Math.min(1.14, wide + bend * 0.1), Math.max(0.82, high - bend * 0.14)];
            }
            // The own one gets taller to see the note that comes, and the other one to see it go.
            const heard = !who ? span(t, BOUNCE + 60, BOUNCE + 380) : span(t, 5080, 5330);
            if (heard > 0 && heard < 1) [wide, high] = [1 - 0.05 * Math.sin(heard * Math.PI), 1 + 0.1 * Math.sin(heard * Math.PI)];
            const onKeys = key !== undefined, ground = onKeys ? y : home.y;
            if (!up) y += onKeys ? Math.round(clamp(this.dip(stage, key, t, []), 0, 1.3) * deep) - deep : this.swing(stage, this.string(state, x), t);
            else if (onKeys) y -= deep * (1 - span(t, last.leave, last.leave + 60));
            if (onKeys || t < 4500) {
                this.shadow(stage, x, ground, mon.w * scale, up);
            }
            const look = {flip: right, scale, wide, high};
            const {halo} = state.paint;  // On light keys, pale Pokémon get a darker rim.
            if (halo) [[-0.5, 0], [0.5, 0], [0, -0.5], [0, 0.5]].forEach(([dx, dy]) => stage.pokemon(mon, x + dx, y - up + dy, {...look, paint: halo, amount: 1, alpha: 0.4}));
            stage.pokemon(mon, x, y - up, look);
            const turn = who ? span(t, ARRIVE + 20, ARRIVE + 20 + TURN) : 1 - span(t, NOTE - TURN, NOTE);
            if (turn < 1) this.wipe(stage, x, y, mon, scale, who, turn);
        },

        // On the keys, smaller and paler the higher it jumps
        shadow({g, H, state}, x, ground, wide, up = 0) {
            const shade = wide * 0.38 * (1 - Math.min(0.55, (up / H) * 1.6));
            g.fillStyle = state.paint.shade;
            g.globalAlpha = up ? 0.3 : 0.5;
            for (let row = -3; row <= 2; row += 1) {
                const half = Math.round(shade * Math.sqrt(1 - ((row + 0.5) / 3) ** 2));
                g.fillRect(Math.round(x - half), Math.round(ground) + row, half * 2, 1);
            }
            g.globalAlpha = 1;
        },

        // From the feet up, a Pokémon comes out of its note, or goes into it: what is above the line is taken
        // away again, and at the line it is made of light.
        wipe(stage, x, y, mon, scale, who, part) {
            const {fine: g, cell, state, dither} = stage, unit = cell / 2, tall = mon.h * scale, wide = Math.ceil(mon.w * scale * 0.6) + 2;
            const line = this.line(y, tall, who ? part : 1 - part), left = Math.round(x) - wide, away = who ? -1 : 1;
            if (who) g.clearRect(left * unit, 0, wide * 2 * unit, Math.max(0, line - 6) * unit);
            else g.clearRect(left * unit, (line + 6) * unit, wide * 2 * unit, (tall + 20) * unit);
            g.save();
            g.fillStyle = css(state.bright[who]);
            for (let row = -6; row <= 6; row += 1) for (let i = left; i < left + wide * 2; i += 1) {
                const far = row * away, there = dither(i, line + row);
                if (far > 0 && far / 7 > there) g.clearRect(i * unit, (line + row) * unit, unit, unit);
                else if ((far + 7) / 9 > there) {
                    g.globalCompositeOperation = 'source-atop';
                    g.fillRect(i * unit, (line + row) * unit, unit, unit);
                }
            }
            g.restore();
        },

        // The other one, as long as it is a note: off the lowest string in a high arc, onto its key, and up again
        // as a Pokémon.
        traveller(stage, t) {
            const {state, theirs, span, home, clamp} = stage, {trip, own, bright, small} = state, art = this.pick(stage, 1, 1);
            if (t < trip[0].t || t > ARRIVE + 20 + TURN) return;
            const i = t < BOUNCE ? 0 : 1, [from, to] = [trip[i], trip[i + 1]], high = 8;
            const spot = (k) => {  // Up and down as heavy things do: the higher side takes longer.
                const fall = to.y - from.y, top = high + Math.max(0, -fall), turn = Math.sqrt(top) / (Math.sqrt(top) + Math.sqrt(top + fall)), far = k < turn ? 1 - k / turn : (k - turn) / (1 - turn);
                return {x: from.x + (to.x - from.x) * k, y: from.y - top + (k < turn ? top : top + fall) * far * far};
            };
            const part = Math.min(1, span(t, from.t, to.t)), {x, y} = spot(part), hit = t - (i ? t < ARRIVE ? BOUNCE : ARRIVE : -9999);
            for (let n = 7; n > 0 && t < ARRIVE; n -= 1) {
                const past = part - n * 0.06;
                if (past > 0) { const old = spot(past); stage.dot(old.x - 1, old.y - 5, css(n < 4 ? bright[1] : own[1]), n < 3 ? 3 : n < 5 ? 2 : 1); }
            }
            const give = hit < 220 ? Math.cos((hit / 220) * Math.PI * 1.5) * (1 - hit / 220) : 0, lands = t >= ARRIVE;
            const look = {wide: 1 + give * 0.22, high: 1 - give * 0.26, lean: lands ? 0 : i ? 3 * (1 - part) : 3};
            if (lands) Object.assign(look, {line: this.line(home.y, theirs.h * small, clamp((t - ARRIVE - 20) / TURN)), side: 1});
            this.note(stage, art, x, y, look);
        },
    });
})();
