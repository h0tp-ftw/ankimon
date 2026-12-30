// Paper plane: the player's Pokémon leaps into a sheet of paper on a desk and becomes a drawing. The sheet folds
// itself into a plane, the drawing jumps out of its fold, gets its colors back, waves, and flies out of the window.
// Over a city of cut paper it meets another plane: their noses touch, and in front of the moon it waves once more.
// The other one comes in and lands. Its Pokémon hops up, the paper opens flat under it, and there it stands.
(() => {
    'use strict';

    const RAD = Math.PI / 180;
    // Night: indigo and cream paper, and only the curtains and the plane are coral. Day: a clear morning.
    const NIGHT = {
        sky: ['#0f153e', '#172059', '#243176', '#394997', '#5a6bb8', '#97a4dc'],
        moon: ['#e2cd9b', '#f2e2ba', '#fff4d8'], cloud: ['#4657a2', '#6f7fc4', '#c6cdf0'], halo: '#6f7fc4',
        far: {walls: ['#4c5aa2', '#5564ac', '#45539a'], shade: '#3f4c90', roofs: ['#3e4b90', '#46549b'], tile: '#374385', edge: '#93a0da', glow: '#f6e6bf', pane: '#3b478a'},
        mid: {walls: ['#313c7d', '#394586', '#2b3573'], shade: '#262f68', roofs: ['#242d66', '#2a3470'], tile: '#1c2456', edge: '#7a87cb', glow: '#ffe6aa', pane: '#1e2658'},
        near: {walls: ['#1d2556', '#232c61', '#18204d'], shade: '#141a42', roofs: ['#2f3a7a', '#171d49', '#3b4789'], tile: '#0f1437', edge: '#d8d0d6', glow: '#ffe19a', pane: '#0f1436'},
        wall: '#1f2758', motif: '#293267', lit: '#38437f', frame: ['#656da2', '#d0c4b8', '#fff3da'], cloth: ['#97304a', '#dc5859', '#ff9080'], metal: ['#8a83a4', '#dccfbf', '#fff6e2'],
        desk: ['#1a214e', '#323d7a', '#414e8d', '#e4d6c0'], front: '#1a204c', ink: '#22214c', shadow: '#10143a', cast: '#0d1136', paper: '#fff3da', dim: '#5b63a8', smoke: ['#7985c6', '#a9b3e2', '#e4e6f6'], cat: ['#cdc1b8', '#fff3da'],
        planes: [['#ff7562', '#86285a'], ['#f3dcb0', '#6d6aa2']], books: ['#4c5aa6', '#d9cbb8', '#6f7fc4'],
    };
    const DAY = {
        sky: ['#58ade2', '#7fc4ea', '#abdcf0', '#d3ecee', '#f4f3da', '#fff0c2'],
        moon: ['#ffdf86', '#ffefb4', '#fffbe4'], cloud: ['#bcdcec', '#e6f3f6', '#ffffff'], halo: '#d9eee6',
        far: {walls: ['#bfdedd', '#cbe4df', '#b5d7dc'], shade: '#a6cdd6', roofs: ['#a2cdd4', '#afd2cf'], tile: '#94c2cc', edge: '#ffffff', glow: '#93c0cd', pane: '#93c0cd'},
        mid: {walls: ['#ffe4c0', '#fbd7bb', '#f6ecd2'], shade: '#efc6a4', roofs: ['#f2a58a', '#86c5bd', '#f3bf7f'], tile: '#d98f7c', edge: '#ffffff', glow: '#8bbcc9', pane: '#8bbcc9'},
        near: {walls: ['#fff4de', '#ffdcc4', '#dcefe2'], shade: '#e2cdb8', roofs: ['#e56f58', '#3f9a97', '#e9a243'], tile: '#b9543f', edge: '#ffffff', glow: '#4f95b8', pane: '#4f95b8'},
        wall: '#f1e2c8', motif: '#e6d3b2', lit: '#fbf1dc', frame: ['#a9bfc4', '#dfe9e6', '#ffffff'], cloth: ['#4f9f9f', '#6fbcb2', '#a5dccd'], metal: ['#c4553f', '#ec7a5a', '#ffb48f'],
        desk: ['#a8683d', '#cf8f55', '#e2a96b', '#ffdfa8'], front: '#8b5232', ink: '#4a3c4e', shadow: '#5d3524', cast: '#2f4a86', paper: '#fffaf0', dim: '#7d86ad', smoke: ['#cfdfe2', '#eef4f2', '#ffffff'], cat: ['#c9713f', '#f0a062'],
        planes: [['#f2614c', '#8c2b4c'], ['#ffdf9e', '#9a6a5c']], books: ['#e56f58', '#6fbcb2', '#3f9a97'],
    };

    // ---------------- Cut paper ----------------
    // Whatever `inside` says is paper, with light on the edges to the right and shade on those to the left
    function cut(pen, x, y, width, height, inside, [shade, face, edge]) {
        for (let row = 0; row < height; row += 1) for (let i = 0; i < width; i += 1) {
            if (!inside(i, row)) continue;
            pen.fillStyle = !inside(i, row - 1) || !inside(i + 1, row) ? edge : !inside(i - 1, row) || !inside(i, row + 1) ? shade : face;
            pen.fillRect(x + i, y + row, 1, 1);
        }
    }

    // The low sun throws the shadow of a layer up and to the left, on the one behind it.
    function layered(stage, art, shadow) {
        const both = stage.canvas(art.width, art.height), pen = stage.context(both);
        pen.globalAlpha = 0.28;
        pen.drawImage(stage.tinted(art, shadow), -2, -1);
        pen.globalAlpha = 1;
        pen.drawImage(art, 0, 0);
        return both;
    }

    function panes(pen, x, y, w, h, unit, c, random, share) {
        const [wide, high] = [unit > 1.3 ? 4 : 3, unit > 1.3 ? 5 : 4], step = wide + 3;
        const across = Math.floor((w - 3) / step), left = x + Math.round((w - across * step + 3) / 2);
        for (let row = y; row < y + h; row += high + 4) for (let i = 0; i < across; i += 1) {
            const lit = random() < share;
            pen.fillStyle = c.tile;
            pen.fillRect(left + i * step - 1, row - 1, wide + 1, high + 1);
            pen.fillStyle = lit ? c.glow : c.pane;
            pen.fillRect(left + i * step, row, wide, high);
            if (lit && wide > 3) { pen.fillStyle = c.tile; pen.fillRect(left + i * step + (wide >> 1), row, 1, high); }
            pen.fillStyle = c.edge;
            pen.fillRect(left + i * step - 1, row + high, wide + 2, 1);
        }
    }

    // One house like a folded card: its left half lies in the shade. Returns where a cat or smoke could be.
    function house(pen, kind, x, y, w, foot, unit, c, random) {
        const box = (left, top, width, height, color) => { pen.fillStyle = color; pen.fillRect(Math.round(left), Math.round(top), Math.round(width), Math.round(height)); };
        const [wall, roof] = [c.walls[Math.floor(random() * c.walls.length)], c.roofs[Math.floor(random() * c.roofs.length)]];
        const half = Math.floor(w / 2);
        const body = (top) => { box(x, top, w, foot - top, wall); box(x, top, Math.max(2, Math.round(w * 0.16)), foot - top, c.shade); box(x + w - 1, top, 1, foot - top, c.edge); };
        let spot = {x: x + half, y};
        if (kind === 'gable') {
            const high = Math.round(w * 0.55);
            body(y + high);
            for (let row = 0; row < high; row += 1) {
                const out = Math.round(((row + 1) * half) / high);
                box(x + half - out, y + row, out * 2 + (w % 2), 1, wall);
                box(x + half - out, y + row, Math.min(out, Math.round(w * 0.16)), 1, c.shade);
            }
            for (let row = -2; row < high + 1; row += 1) {
                const out = Math.round(((row + 2) * half) / high);
                box(x + half - out - 1, y + row, 3, 2, roof);
                box(x + half + out - 1 + (w % 2), y + row, 3, 2, roof);
                box(x + half + out + 1 + (w % 2), y + row, 1, 1, c.edge);
            }
            if (w > 15) panes(pen, x + half - 4, y + Math.round(high * 0.5), 9, 3, unit, c, random, 0.6);
            panes(pen, x + 2, y + high + 4, w - 3, foot, unit, c, random, 0.45);
            spot.y = y - 2;
        } else if (kind === 'long') {
            const high = Math.round(w * 0.36), slope = Math.round(high * 0.6);
            body(y + high);
            for (let row = 0; row < high; row += 1) {
                const out = Math.round((slope * (high - row)) / high);
                box(x - 1 + out, y + row, w + 2 - out * 2, 1, row % 3 === 2 ? c.tile : roof);
                if (row % 3 !== 2) for (let i = x + out + ((row / 3) & 1 ? 2 : 4); i < x + w - out; i += 5) box(i, y + row, 1, 1, c.tile);
                box(x + w - out, y + row, 1, 1, c.edge);
            }
            box(x - 1 + slope, y, w + 2 - slope * 2, 1, c.edge);
            box(x - 2, y + high, w + 4, 1, c.edge);
            box(x - 1, y + high + 1, w + 2, 1, c.shade);
            const smoke = x + Math.round(w * 0.68);
            box(smoke, y - 5 * unit, 4 * unit, 8 * unit, wall);
            box(smoke, y - 5 * unit, 1, 8 * unit, c.shade);
            box(smoke - 1, y - 5 * unit - 2, 4 * unit + 2, 2, c.edge);
            panes(pen, x + 1, y + high + 5, w - 2, foot, unit, c, random, 0.5);
            spot = {x: x + Math.round(w * 0.36), y, smoke: {x: smoke + 2 * unit, y: y - 5 * unit - 3}};
        } else if (kind === 'flat') {
            body(y);
            box(x - 1, y, w + 2, 3, wall);
            box(x - 1, y, w + 2, 1, c.edge);
            box(x - 1, y + 3, w + 2, 1, c.shade);
            const tank = x + Math.round(w * 0.14), size = Math.round(8 * unit);
            for (const leg of [1, size - 2]) box(tank + leg, y - 4 * unit, 1, 4 * unit, c.tile);
            box(tank, y - 4 * unit - size, size, size, roof);
            box(tank, y - 4 * unit - size, 2, size, c.tile);
            box(tank + size - 1, y - 4 * unit - size, 1, size, c.edge);
            for (let row = 0; row < size / 3; row += 1) box(tank - 1 + row * 1.5, y - 4 * unit - size - row - 1, size + 2 - row * 3, 1, row ? roof : c.edge);
            panes(pen, x + 1, y + 7, w - 2, foot, unit, c, random, 0.45);
            spot.x = x + Math.round(w * 0.7);
        } else {  // A tower with a tall roof
            const high = Math.round(w * 1.9);
            body(y + high);
            for (let row = 0; row < high; row += 1) {
                const out = Math.round((row / high) ** 1.25 * (half + 2));
                box(x + half - out, y + row, out * 2 + 1, 1, row % 4 === 3 ? c.tile : roof);
                box(x + half - out, y + row, Math.ceil(out * 0.7), 1, c.tile);
                box(x + half + out, y + row, 1, 1, c.edge);
            }
            box(x + half, y - 5, 1, 6, c.edge);
            box(x - 2, y + high, w + 4, 1, c.edge);
            const [cx, cy, r] = [x + half, y + high + Math.round(w * 0.55), Math.round(w * 0.27)];
            for (let row = -r; row <= r; row += 1) { const out = Math.round(Math.sqrt(r * r - row * row)); box(cx - out, cy + row, out * 2 + 1, 1, c.glow); }
            box(cx, cy - r + 1, 1, r, c.tile);
            box(cx, cy, r - 1, 1, c.tile);
            panes(pen, x + 1, y + high + w + 4, w - 2, foot, unit, c, random, 0.5);
            spot.y = y - 5;
        }
        return spot;
    }

    function city(stage, width, height, c, cast, {unit, kinds, tops, size}) {
        const {random} = stage, art = stage.canvas(width, height), pen = stage.context(art), spots = [];
        let x = -Math.round(5 * unit);
        for (let i = 0; x < width; i += 1) {
            const kind = kinds[i % kinds.length];
            const w = Math.round(unit * (kind === 'tower' ? size * 0.62 : kind === 'long' ? size * 1.5 : size) * (0.88 + random() * 0.24));
            const y = Math.round((tops[i % tops.length] + random() * 0.05) * height);
            spots.push({...house(pen, kind, x, y, w, height, unit, c, random), kind, left: x, w});
            x += w + (random() < 0.4 ? 1 : 0);
        }
        return {art: layered(stage, art, cast), spots};
    }

    // ---------------- The room ----------------
    function drawing(stage, art, scale, paper, ink) {  // A Pokémon in crayon: strokes over pale colors
        const [w, h] = [Math.max(1, Math.round(art.width * scale)), Math.max(1, Math.round(art.height * scale))];
        const target = stage.canvas(w, h), pen = target.getContext('2d', {willReadFrequently: true});
        pen.imageSmoothingEnabled = scale < 1;
        pen.imageSmoothingQuality = 'high';
        pen.drawImage(art, 0, 0, w, h);
        const image = pen.getImageData(0, 0, w, h), {data} = image, solid = [];
        for (let i = 3; i < data.length; i += 4) solid.push(data[i] > 110);
        const [white, line] = [stage.rgb(paper), stage.rgb(ink)];
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const at = y * w + x, n = at * 4;
            const edge = !x || !y || x === w - 1 || y === h - 1 || !solid[at - 1] || !solid[at + 1] || !solid[at - w] || !solid[at + w];
            const dark = data[n] * 0.3 + data[n + 1] * 0.59 + data[n + 2] * 0.11 < 62;
            const share = edge || dark ? 0.78 : (x + y) % 4 === 0 ? 0.12 : (x + y) % 4 === 2 ? 0.62 : 0.48;
            for (let i = 0; i < 3; i += 1) data[n + i] = Math.round(white[i] + ((edge || dark ? line[i] : data[n + i]) - white[i]) * share);
            data[n + 3] = solid[at] ? 255 : 0;
        }
        pen.putImageData(image, 0, 0);
        return target;
    }

    function room(stage, c, extras) {
        const {W, H, home, light, random} = stage;
        const [wall, desk] = [stage.canvas(W, H), stage.canvas(W, H)], pen = stage.context(wall);
        const wide = Math.round(Math.min(W * 0.72, H * 1.02) / 2), top = Math.round(H * 0.06), back = home.y - Math.round(H * 0.095), sill = back - 9;
        const bow = Math.round(wide * 0.52), middle = Math.round(W / 2);
        // Half the width of the opening at a height: straight sides, and an arch on top
        const half = (y, more = 0) => {
            const up = top + bow - y;
            if (y > sill || up >= bow + more) return -1;
            return up <= 0 ? wide + more : Math.round((wide + more) * Math.sqrt(1 - (up / (bow + more)) ** 2));
        };
        pen.fillStyle = c.wall;
        pen.fillRect(0, 0, W, H);
        pen.fillStyle = c.motif;
        for (let y = 3; y < back; y += 9) for (let x = (Math.floor(y / 9) % 2) * 7 + (middle % 14) - 14; x < W; x += 14) {
            for (const [dx, dy, w, h] of [[2, 0, 1, 5], [0, 1, 2, 1], [1, 2, 1, 1], [3, 1, 2, 1], [3, 2, 1, 1]]) pen.fillRect(x + dx, y + dy, w, h);
        }
        // Light comes in: at dusk a warm rim around the window, by day a pale one.
        for (let y = 0; y < back; y += 1) for (let x = 0; x < W; x += 1) {
            const far = Math.hypot((x - middle) / (wide * 1.75), (y - (top + sill) * 0.55) / ((sill - top) * 0.98));
            if (1.12 - far > stage.dither(x, y) * 0.75) { pen.globalAlpha = 0.5; pen.fillStyle = c.lit; pen.fillRect(x, y, 1, 1); }
        }
        pen.globalAlpha = 1;
        for (let i = 0; i < extras.length; i += 1) {  // Drawings of earlier guests on the wall
            const [way, row, column] = [i % 2 ? 1 : -1, (i >> 1) % 3, Math.floor(i / 6)];
            const [w, h] = [22, 26], x = middle + way * (wide + 31 + column * 36 + ((row + column) % 2) * 6) - (w >> 1), y = top + 6 + row * Math.max(34, Math.round((sill - top) * 0.3)) + column * 5;
            if (x < 2 || x + w > W - 2 || y + h > back - 4) continue;
            pen.globalAlpha = 0.3; pen.fillStyle = '#1b1038'; pen.fillRect(x - 1, y + 1, w, h + 1); pen.globalAlpha = 1;
            pen.fillStyle = light ? c.paper : stage.mix(c.paper, c.wall, 0.26);
            pen.fillRect(x, y, w, h);
            pen.fillStyle = light ? '#e3d6c0' : stage.mix(c.paper, c.wall, 0.55);
            pen.fillRect(x, y + h - 1, w, 1); pen.fillRect(x, y, 1, h);
            // Without sprites, Poké Balls
            const art = extras[i] || TradeShow.drawBall(stage.canvas(11, 11)), small = drawing(stage, art, extras[i] ? Math.min(18 / art.width, 19 / art.height) : 1, light ? c.paper : stage.mix(c.paper, c.wall, 0.26), c.ink);
            pen.drawImage(small, x + ((w - small.width) >> 1), y + 4 + ((19 - small.height) >> 1));
            pen.fillStyle = c.books[i % 3];
            pen.fillRect(x + (w >> 1) - 3, y - 2, 7, 3);
        }
        // The frame: a shaded side, a face, and light on its inner edge
        const rim = 5;
        for (let y = top - rim; y <= sill; y += 1) {
            const [out, face, inner] = [half(y, rim), half(y, 3), half(y, 1)];
            for (const [size, color] of [[out, c.frame[0]], [face, c.frame[1]], [inner, c.frame[2]]]) if (size >= 0) { pen.fillStyle = color; pen.fillRect(middle - size, y, size * 2 + 1, 1); }
            const open = half(y);
            if (open >= 0) pen.clearRect(middle - open, y, open * 2 + 1, 1);
        }
        // Its two wings stand open to the outside, half behind the curtains.
        const leaf = Math.round(wide * 0.2), bars = [top + bow, Math.round((top + bow + sill) / 2)];
        for (const way of [-1, 1]) for (let i = 0; i < leaf; i += 1) {
            const x = middle + way * (wide - i), foot = sill - Math.round(i * 0.4), sink = (y) => Math.round(y + ((sill - y) / (sill - top)) * i * 0.5);
            let y = top;
            while (half(y) < wide - i) y += 1;
            y = sink(y);
            pen.fillStyle = i === leaf - 1 ? c.frame[2] : c.frame[1];
            if (i < 1 || i > leaf - 4) { pen.fillRect(x, y, 1, foot - y); continue; }
            for (const [at, high] of [[y, 2], [sink(bars[0]), 2], [sink(bars[1]), 1], [foot - 2, 2]]) pen.fillRect(x, at, 1, high);
        }
        const box = (x, y, width, height, color, on = pen) => { on.fillStyle = color; on.fillRect(Math.round(x), Math.round(y), Math.round(width), Math.round(height)); };
        box(middle - wide - 9, sill + 5, wide * 2 + 19, 2, c.frame[0]);
        box(middle - wide - 9, sill + 1, wide * 2 + 19, 4, c.frame[1]);
        box(middle - wide - 9, sill, wide * 2 + 19, 1, c.frame[2]);

        // The desk: boards that run away from us, a bright edge, and drawers below
        const on = stage.context(desk), front = Math.max(home.y + 8, Math.min(stage.foot + 1, home.y + 14));
        const put = (x, y, width, height, color) => box(x, y, width, height, color, on);
        for (let y = back; y < front; y += 1) {
            const deep = (y - back) / (front - back);
            put(0, y, W, 1, c.desk[1]);
            for (let i = -24; i <= 24; i += 1) put(middle + i * 22 * (0.72 + deep * 0.36) + 8, y, 1, 1, c.desk[0]);
            for (let x = 0; x < W; x += 1) {
                const far = Math.hypot((x - middle) / (W * 0.3 + 26), (deep - 0.45) / 0.75);
                if (1.1 - far > stage.dither(x, y)) put(x, y, 1, 1, c.desk[2]);
            }
        }
        for (let i = 0; i < W / 9; i += 1) put(random() * W, back + 2 + random() * (front - back - 4), 5 + random() * 9, 1, random() < 0.5 ? c.desk[1] : c.desk[2]);
        put(0, back, W, 1, c.desk[0]);
        put(0, front, W, 2, c.desk[3]);
        put(0, front + 2, W, 3, c.desk[1]);
        put(0, front + 5, W, H, c.front);
        put(0, front + 5, W, 2, c.shadow);
        for (let i = -4; i <= 3; i += 1) {
            const [x, y, w] = [middle + i * 74 + 3, front + 11, 68];
            put(x, y, w, H, c.shadow); put(x + 1, y + 1, w - 2, H, c.front); put(x + 1, y + 1, w - 2, 1, c.desk[0]);
            put(x + w / 2 - 4, y + 7, 8, 3, c.shadow); put(x + w / 2 - 4, y + 7, 8, 1, c.desk[3]);
        }
        const shade = (x, y, width, height) => { on.globalAlpha = 0.35; put(x, y, width, height, c.shadow); on.globalAlpha = 1; };

        // A lamp at the left. At dusk it is lit.
        const lamp = Math.max(4, middle - Math.min(wide, 82) + 4), feet = back + 9;
        const lineTo = (x0, y0, x1, y1, thick, color, bright) => {
            const steps = Math.ceil(Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0)));
            for (let i = 0; i <= steps; i += 1) {
                const [x, y] = [x0 + ((x1 - x0) * i) / steps, y0 + ((y1 - y0) * i) / steps];
                put(x, y, thick, thick, color); put(x + thick - 1, y, 1, 1, bright);
            }
        };
        const {metal} = c;
        shade(lamp - 15, feet - 1, 22, 4);
        for (let row = 0; row < 6; row += 1) { const out = [5, 8, 9, 10, 10, 9][row]; put(lamp - out, feet - 6 + row, out * 2 + 1, 1, row === 5 ? metal[0] : row < 2 ? metal[2] : metal[1]); }
        lineTo(lamp - 1, feet - 7, lamp - 13, feet - 30, 3, metal[0], metal[2]);
        lineTo(lamp - 13, feet - 30, lamp + 6, feet - 50, 3, metal[0], metal[2]);
        put(lamp - 15, feet - 32, 6, 6, metal[0]); put(lamp - 14, feet - 31, 4, 4, metal[1]); put(lamp - 12, feet - 31, 2, 1, metal[2]);
        for (let row = 0; row < 14; row += 1) {
            const [left, right] = [lamp + 4 - Math.round(row * 0.42), lamp + 10 + Math.round(row * 1.05)];
            put(left, feet - 57 + row, right - left, 1, row === 13 ? metal[0] : metal[1]);
            put(left, feet - 57 + row, 2 + row * 0.2, 1, metal[0]);
            put(right - 3 - row * 0.2, feet - 57 + row, 2, 1, metal[2]);
        }
        put(lamp + 4, feet - 59, 6, 2, metal[2]);
        put(lamp + 2, feet - 43, 18, 1, light ? c.frame[0] : c.paper);
        if (!light) { put(lamp + 5, feet - 42, 12, 2, '#ffe9b0'); put(lamp + 8, feet - 40, 6, 1, c.paper); }

        // Books with a paper crane on top, and a mug with pencils, at the right
        const right = Math.min(W - 9, middle + Math.min(wide, 82));
        const books = [[34, 7, c.books[0]], [30, 6, c.books[1]], [32, 6, c.books[2]]];
        let up = feet;
        shade(right + 1, feet, 38, 3);
        books.forEach(([w, h, color], i) => {
            const x = right + 12 + [0, 3, -1][i] - 6;
            up -= h;
            put(x, up, w, h, color); put(x, up, w, 1, stage.mix(color, 'white', 0.35)); put(x, up + h - 1, w, 1, stage.mix(color, c.shadow, 0.5));
            put(x + 4, up, 2, h, c.frame[2]); put(x + w - 7, up, 2, h, c.frame[2]);
            put(x + w, up + 1, 2, h - 2, c.paper); put(x + w, up + (h >> 1), 2, 1, c.dim);
        });
        CRANE.forEach((row, y) => [...row].forEach((mark, x) => { if (mark !== '.') put(right + 9 + x, up - CRANE.length + y, 1, 1, {a: c.planes[1][0], b: c.paper, c: stage.mix(c.planes[1][0], c.dim, 0.5)}[mark]); }));
        const mug = right - 8, brim = feet + 3 - 14;
        shade(mug - 11, feet + 1, 22, 3);
        [[-4, 19, c.books[0], -1], [0, 23, stage.theirs.color, 0], [3, 17, stage.mine.color, 1]].forEach(([x, high, color, lean]) => {
            for (let i = 0; i < high; i += 1) {
                const left = mug + x + Math.round((lean * i) / 5);
                put(left, brim - i, 3, 1, i > high - 2 ? c.ink : i > high - 5 ? '#f3cfa0' : color);
                if (i <= high - 5) put(left + 2, brim - i, 1, 1, stage.mix(color, 'white', 0.4));
                if (i > high - 5 && i <= high - 2) put(left + (i - high + 5 > 1 ? 2 : 3), brim - i, 1, 1, c.ink);
            }
        });
        put(mug - 7, brim, 14, 14, c.frame[1]); put(mug - 7, brim, 3, 14, c.frame[0]); put(mug + 5, brim, 2, 14, c.frame[2]); put(mug - 7, brim, 14, 1, c.frame[2]);
        put(mug - 6, brim + 14, 12, 1, c.frame[0]); put(mug - 7, brim + 5, 14, 2, c.cloth[1]);
        for (const [x, y, w, h] of [[-11, 3, 4, 1], [-12, 4, 1, 5], [-11, 9, 4, 1]]) put(mug + x, brim + y, w, h, c.frame[0]);
        // The camera goes out through the opening until nothing of the room is left: how much larger the wall gets,
        // around which height, and how far the desk sinks, as the camera rises over the roofs.
        let near = Math.max(2.1, (W / 2 + 2) / (wide - leaf - 1));
        const low = () => (sill * near - H) / (near - 1) - 2, high = () => ((top + bow - bow * Math.sqrt(1 - Math.min(1, W / 2 / near / wide) ** 2)) * near) / (near - 1) + 2;
        while (high() > low()) near += 0.05;
        const eye = low(), close = 1 + (near - 1) * 1.35;
        return {wall, desk, middle, wide, top, near, eye, close, drop: Math.max(0, H + 2 - eye - (feet - 60 - eye) * close), now: stage.canvas(W, H), cloth: curtain(stage, c, sill - top + 14)};
    }

    const CRANE = [
        '.............b........',
        '............bbc.......',
        '...........bbac.......',
        '..........bbaac......b',
        '.bb......bbaaac.....bb',
        'cbbb....bbaaaac....bb.',
        'c.abb..bbaaaacc...bb..',
        '...abbbbaaaaac...bb...',
        '....abbaaaaaacccbb....',
        '.....aabaaaaaaccb.....',
        '......caaaaaacc.......',
        '.......ccccccc........',
    ];
    const CAT = [
        '..#..#.......',
        '..####.......',
        '..#e#e.......',
        '..####.......',
        '...###.......',
        '..#####......',
        '..######...#.',
        '..#######..##',
        '..#######...#',
        '..#######..##',
        '..##.###..##.',
        '..##.######..',
    ];

    function curtain(stage, c, high) {  // Gathered cloth, 22 cells wide. It is drawn row by row, so that the wind can bend it.
        const art = stage.canvas(25, high), pen = stage.context(art);
        for (let y = 0; y < high; y += 1) for (let x = 0; x < 25; x += 1) {
            const fold = Math.sin(x * 0.95 + Math.sin(y / 17) * 0.8);
            pen.fillStyle = y > high - 4 && y < high - 1 ? c.frame[2] : fold > 0.72 ? c.cloth[2] : fold < -0.35 ? c.cloth[0] : c.cloth[1];
            pen.fillRect(x, y, 1, 1);
        }
        return art;
    }

    // ---------------- The sheet ----------------
    // Every crease runs from the nose of the plane (the middle of the left edge), so the sheet is a fan of
    // eight facets on each side. A fold turns some of them around one crease. In three dimensions this gives
    // the sheet, the plane, and everything between.
    const KEEL = 10, WING = KEEL * RAD, SIDE = 22.5 * RAD, CORNER = 45 * RAD;
    const CREASES = [0, WING, SIDE, CORNER - WING, CORNER, CORNER + WING, 3 * SIDE, 2 * CORNER - WING, 2 * CORNER];
    const SEAT = 0.6, DEEP = Math.tan(WING) * Math.sin(82 * RAD);  // Where the rider stands, as a share of its length, and how high over the keel
    const PLANE = {corners: [1, 1], sides: [1, 1], plane: 1};

    function turned([x, y, z], crease, angle, lift = 0) {
        const [s, c, sa, ca] = [Math.sin(crease), Math.cos(crease), Math.sin(angle), Math.cos(angle)];
        const [along, across] = [x * s + y * c, x * c - y * s], out = across * ca - z * sa;
        return [along * s + out * c, along * c - out * s, across * sa + z * ca + lift];
    }

    // Where a point of a facet is: x across, y from the nose to the tail, z up.
    // fold: the corners and the sides (of the lower and the upper half), and how far it is a plane
    function folded(x, y, facet, side, fold) {
        const [corner, edge] = [fold.corners[side], fold.sides[side]];
        let p = [x, y, 0];
        if (facet > 3) p = turned(p, CORNER, Math.PI * corner, 0.7 * corner);
        if (facet > 1 && facet < 6) p = turned(p, SIDE, Math.PI * edge, 2.1 * edge);
        if ([1, 2, 5, 6].includes(facet)) p = turned(p, WING, -77 * RAD * fold.plane);
        p = turned(p, 0, 82 * RAD * fold.plane);
        return side ? p : [-p[0], p[1], p[2]];
    }

    function facetsOf(a, b) {
        const edge = (angle) => { const far = Math.min(a / Math.max(1e-6, Math.sin(angle)), b / Math.max(1e-6, Math.cos(angle))); return [Math.sin(angle) * far, Math.cos(angle) * far]; };
        const bend = Math.atan2(a, b);
        return CREASES.slice(0, 8).map((from, i) => [[0, 0], edge(from), ...(from < bend && CREASES[i + 1] > bend ? [[a, b]] : []), edge(CREASES[i + 1])]);
    }

    // How a sheet is seen. pose: x, y (fine pixels, where the seat is), size, and turns in degrees. yaw: where its nose
    // points (0 = away from us, 90 = right, 270 = left). climb: nose up. roll: around its own length, so that with
    // roll = tilt - 90 an open sheet whose nose is on the left faces us. tilt: how far we look at it from above.
    function viewOf({a, b}, pose, fold) {
        const turn = (degrees) => [Math.sin(degrees * RAD), Math.cos(degrees * RAD)];
        const [[sr, cr], [sp, cp], [sy, cy], [st, ct]] = [turn(pose.roll), turn(90 - KEEL * fold.plane - (pose.climb || 0)), turn(pose.yaw), turn(pose.tilt)];
        const deep = fold.plane * b * SEAT * DEEP, lens = Math.max(a, b) * 5;
        const spin = ([x, y, z]) => {
            [x, z] = [x * cr + z * sr, z * cr - x * sr];
            [y, z] = [y * cp - z * sp, y * sp + z * cp];
            [x, z] = [x * cy - z * sy, x * sy + z * cy];
            return [x, y * ct + z * st, z * ct - y * st];
        };
        const seen = (p) => { const [x, y, z] = spin([p[0], p[1] - b * SEAT, p[2] - deep]), far = lens / (lens - z); return [pose.x + x * pose.size * far, pose.y + y * pose.size * far, far * lens]; };  // The last runs evenly over a flat face on the screen, z does not.
        return {spin, seen};
    }

    const packed = (canvas) => new Uint32Array(canvas.getContext('2d', {willReadFrequently: true}).getImageData(0, 0, canvas.width, canvas.height).data.buffer);
    const pack = ([r, g, b]) => (255 << 24 | Math.round(b) << 16 | Math.round(g) << 8 | Math.round(r)) >>> 0;

    // One Pokémon's sheet: a little larger than it is, so that it fits on it as a drawing. Every side of it is there
    // in five shades, from the darkest to one in full light.
    function sheetOf(stage, mon, [color, dark], c) {
        const {width: FW, height: FH} = stage.fine.canvas, unit = mon.unit / 2, [w, h] = [mon.art.width * unit, mon.art.height * unit];
        const scale = Math.min(1, (FW * 0.9) / (w * 1.4), (stage.home.y * 2 - FH * 0.07) / (h * 1.16), (FW * 0.9) / (h * 1.16 * 1.25));
        const tall = Math.max(68, h * scale * 1.16), a = Math.round(tall / 2), b = Math.round(Math.max(98, w * scale * 1.4, tall * 1.25)), foot = Math.round(tall * 0.07);
        const shades = (paint, shade) => {
            const canvas = stage.canvas(a * 2, b), pen = stage.context(canvas);
            paint(pen);
            const flat = packed(canvas);
            return [[shade, 0.66], [shade, 0.42], [shade, 0.18], [shade, 0], ['#ffffff', 0.3]].map(([to, share]) => {
                const goal = stage.rgb(to);
                return flat.map((texel) => pack([0, 8, 16].map((shift, i) => { const part = (texel >>> shift) & 255; return part + (goal[i] - part) * share; })));
            });
        };
        const blank = (pen) => { pen.fillStyle = c.paper; pen.fillRect(0, 0, a * 2, b); pen.fillStyle = stage.mix(c.paper, c.dim, 0.1); for (let i = 0; i < (a * b) / 130; i += 1) pen.fillRect(Math.floor(stage.random() * a * 2), Math.floor(stage.random() * b), 1, 2); };
        // The nose of the sheet is on the left when we look at it, so a picture on it lies on its side.
        const place = (art) => (pen) => { blank(pen); pen.setTransform(0, 1, -1, 0, a * 2, 0); pen.drawImage(art, Math.round((b - art.width) / 2), a * 2 - foot - art.height); };
        const plain = stage.canvas(w * scale, h * scale), pen = stage.context(plain);
        pen.drawImage(mon.art, 0, 0, plain.width, plain.height);
        const ring = [mon.color, stage.mix(color, 'white', 0.55)].map((paint) => pack(stage.rgb(paint)));
        const flat = stage.canvas(a * 2, b), on = flat.getContext('2d'), image = on.createImageData(a * 2, b), dots = new Uint32Array(image.data.buffer), base = pack(stage.rgb(color));
        for (let v = 0; v < b; v += 1) for (let u = 0; u < a * 2; u += 1) {
            const far = Math.hypot(u + 0.5 - a, v) / b;  // Every fold turns around the nose, so a ring around it stays whole.
            dots[v * a * 2 + u] = far > 0.4 && far < 0.49 ? ring[0] : (far > 0.38 && far <= 0.4) || (far >= 0.49 && far < 0.51) ? ring[1] : base;
        }
        on.putImageData(image, 0, 0);
        return {
            a, b, foot, scale, facets: facetsOf(a, b), line: pack(stage.rgb(stage.mix(dark, c.ink, 0.6))),
            dark: stage.mix(color, dark, 0.7), blank: shades(blank, c.dim), colored: shades(place(plain), c.dim), drawn: shades(place(drawing(stage, mon.art, unit * scale, c.paper, c.ink)), c.dim),
            back: shades((pen2) => pen2.drawImage(flat, 0, 0), dark),
        };
    }

    // The Pokémon cut out of paper, with a rim, in every size that it can have on its way. Each size is made
    // for itself, so that its pixels stay whole.
    function cutouts(stage, mon, base, extra, {paper, ink}) {
        const sizes = [...extra];
        const rimmed = (mini, rim) => {
            const art = stage.canvas(mini.width + rim * 2, mini.height + rim + 1), on = stage.context(art), white = stage.tinted(mini, paper);
            for (let y = -rim; y <= 1; y += 1) for (let x = -rim; x <= rim; x += 1) if (Math.abs(x) + Math.abs(y) <= rim) on.drawImage(white, rim + x, rim + y);
            on.drawImage(mini, rim, rim);
            return art;
        };
        for (let size = Math.max(...extra); size > 0.09; size *= 0.965) sizes.push(size);
        const made = sizes.sort((one, two) => two - one).map((size) => {
            const k = base * size, [w, h] = [Math.max(2, Math.round(mon.art.width * k)), Math.max(2, Math.round(mon.art.height * k))], rim = size * base > 0.7 ? 2 : 1;
            const mini = stage.canvas(w, h), pen = mini.getContext('2d', {willReadFrequently: true});
            pen.imageSmoothingEnabled = k < 1; pen.imageSmoothingQuality = 'high';
            pen.drawImage(mon.art, 0, 0, w, h);
            if (k < 1) {
                const image = pen.getImageData(0, 0, w, h);
                for (let i = 3; i < image.data.length; i += 4) image.data[i] = image.data[i] > 105 ? 255 : 0;
                pen.putImageData(image, 0, 0);
            }
            return {size, art: rimmed(mini, rim)};
        });
        const cut = (size) => made.reduce((best, one) => (Math.abs(Math.log(one.size / size)) < Math.abs(Math.log(best.size / size)) ? one : best)).art;
        // The drawing, cut out in the same way. Its colors come back from the top down to `share`, in dots.
        const drawn = rimmed(drawing(stage, mon.art, base, paper, ink), base > 0.7 ? 2 : 1), mixed = stage.canvas(drawn.width, drawn.height), pen = stage.context(mixed);
        const waking = (share) => {
            pen.clearRect(0, 0, mixed.width, mixed.height);
            for (let y = 0; y < mixed.height; y += 1) pen.drawImage(y / mixed.height + (stage.dither(y, y >> 2) - 0.5) * 0.16 < share ? cut(1) : drawn, 0, y, mixed.width, 1, 0, y, mixed.width, 1);
            return mixed;
        };
        return {cut, waking};
    }

    // Draws sheets on the fine layer with a depth for every pixel, so that flaps lie over each other as they should.
    function printer(stage) {
        const {fine} = stage, {width: FW, height: FH} = fine.canvas, size = FW * FH;
        const [near, texel, tone, piece] = [new Float32Array(size), new Int32Array(size), new Uint8Array(size), new Uint8Array(size)];
        const canvas = stage.canvas(FW, FH), pen = canvas.getContext('2d'), image = pen.createImageData(FW, FH), out = new Uint32Array(image.data.buffer);
        const box = [0, 0, 0, 0];

        function fill([p, q, r], id, light, w, h) {
            const area = (q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1]);
            if (Math.abs(area) < 0.05) return;
            const slope = (i) => [((q[i] - p[i]) * (r[1] - p[1]) - (r[i] - p[i]) * (q[1] - p[1])) / area, ((r[i] - p[i]) * (q[0] - p[0]) - (q[i] - p[i]) * (r[0] - p[0])) / area];
            const [[zx, zy], [ux, uy], [vx, vy]] = [slope(2), slope(3), slope(4)];
            const [top, foot] = [Math.max(box[1], Math.ceil(Math.min(p[1], q[1], r[1]) - 0.5)), Math.min(box[3] - 1, Math.ceil(Math.max(p[1], q[1], r[1]) - 0.5) - 1)];
            for (let y = top; y <= foot; y += 1) {
                const at = y + 0.5;
                let [left, right] = [Infinity, -Infinity];
                for (const [m, n] of [[p, q], [q, r], [r, p]]) {
                    if ((m[1] <= at) === (n[1] <= at)) continue;
                    const x = m[0] + ((n[0] - m[0]) * (at - m[1])) / (n[1] - m[1]);
                    if (x < left) left = x;
                    if (x > right) right = x;
                }
                const [from, to] = [Math.max(box[0], Math.ceil(left - 0.5)), Math.min(box[2] - 1, Math.ceil(right - 0.5) - 1)];
                const [dx, dy] = [from + 0.5 - p[0], at - p[1]];
                let [z, u, v] = [p[2] + dx * zx + dy * zy, p[3] + dx * ux + dy * uy, p[4] + dx * vx + dy * vy];
                for (let x = from, n = y * FW + from; x <= to; x += 1, n += 1, z += zx, u += ux, v += vx) {
                    if (piece[n] && z <= near[n]) continue;
                    near[n] = z; tone[n] = light; piece[n] = id;
                    texel[n] = (v < 0 ? 0 : v >= h ? h - 1 : v | 0) * w + (u < 0 ? 0 : u >= w ? w - 1 : u | 0);
                }
            }
        }

        // `cut`: from the top down to there, as a share, the front shows `upper`, and below it `lower`.
        return function print(sheet, pose, fold, {upper = sheet.blank, lower = upper, cut = 0} = {}) {
            const {a, b} = sheet, {spin, seen} = viewOf(sheet, pose, fold), shapes = [], sun = [0.3, -0.5, 0.68].map((part, i) => stage.lerp(part, [0.05, -0.86, 0.5][i], fold.plane));
            let [left, top, right, foot] = [FW, FH, 0, 0];
            for (let side = 0; side < 2; side += 1) sheet.facets.forEach((points, facet) => {
                const spots = points.map(([x, y]) => folded(x, y, facet, side, fold)), flat = spots.map(seen), wing = [1, 2, 5, 6].includes(facet);
                for (const [x, y] of flat) { left = Math.min(left, x); right = Math.max(right, x); top = Math.min(top, y); foot = Math.max(foot, y); }
                const last = spots.length - 1, [m, n] = [1, last].map((i) => spots[i].map((part, k) => part - spots[0][k]));
                let normal = spin([m[1] * n[2] - m[2] * n[1], m[2] * n[0] - m[0] * n[2], m[0] * n[1] - m[1] * n[0]]);
                const long = Math.hypot(...normal) || 1, ahead = (flat[1][0] - flat[0][0]) * (flat[last][1] - flat[0][1]) - (flat[last][0] - flat[0][0]) * (flat[1][1] - flat[0][1]);
                const front = side ? ahead < 0 : ahead > 0;  // The side that we see, by the order of its corners on the screen
                normal = normal.map((part) => part / (normal[2] < 0 ? -long : long));
                const light = Math.max(0, normal[0] * sun[0] + normal[1] * sun[1] + normal[2] * sun[2]) * 3.1 + 0.95 - (wing ? 0 : 1.1 * fold.plane);
                const group = (fold.corners[side] > 0.001 && facet > 3 ? 1 : 0) + (fold.sides[side] > 0.001 && facet > 1 && facet < 6 ? 2 : 0) + (fold.plane > 0.001 ? (wing ? 4 : 0) + side * 8 : 0);
                points.forEach(([x, y], i) => flat[i].push(side ? a + x : a - x, y));
                shapes.push({flat, id: 1 + group + (front ? 0 : 64), light: Math.round(stage.clamp(light, 0, 4) * 2)});
            });
            [box[0], box[1], box[2], box[3]] = [Math.max(1, Math.floor(left) - 1), Math.max(1, Math.floor(top) - 1), Math.min(FW - 1, Math.ceil(right) + 2), Math.min(FH - 1, Math.ceil(foot) + 2)];
            if (box[2] <= box[0] || box[3] <= box[1]) return;
            for (let y = box[1] - 1; y <= box[3]; y += 1) piece.fill(0, y * FW + box[0] - 1, y * FW + box[2] + 1);
            for (const {flat, id, light} of shapes) for (let i = 1; i < flat.length - 1; i += 1) fill([flat[0], flat[i], flat[i + 1]], id, light, a * 2, b);

            // Colors, creases, the shadow that a flap throws, and a dark line around all of it
            const far = Math.max(1, Math.round(4 * pose.size)), deep = Math.max(1, pose.size) * 1.1;
            for (let y = box[1]; y < box[3]; y += 1) for (let x = box[0], n = y * FW + x; x < box[2]; x += 1, n += 1) {
                const id = piece[n];
                if (!id && ((piece[n - 1] && piece[n + 1]) || (piece[n - FW] && piece[n + FW]))) { out[n] = out[n - 1] || out[n - FW]; continue; }  // A seam between two facets
                if (!id) { out[n] = piece[n - 1] || piece[n + 1] || piece[n - FW] || piece[n + FW] ? sheet.line : 0; continue; }
                let step = tone[n];
                const [beside, below] = [piece[n + 1], piece[n + FW]];
                if ((beside && beside !== id) || (below && below !== id)) step -= 3;
                const over = y - far >= box[1] && x + far < box[2] ? n - far * FW + far : n;
                if (piece[over] && piece[over] !== id && near[over] > near[n] + deep) step -= 3;
                step = step < 0 ? 0 : step;
                const at = (step >> 1) + (step & 1 && (x + y) & 1 ? 1 : 0), down = 1 - (texel[n] % (a * 2)) / (a * 2);
                out[n] = (id & 64 ? sheet.back : down + (stage.dither(x, y) - 0.5) * 0.08 < cut ? upper : lower)[at][texel[n]];
            }
            pen.putImageData(image, 0, 0, box[0], box[1], box[2] - box[0], box[3] - box[1]);
            fine.drawImage(canvas, box[0], box[1], box[2] - box[0], box[3] - box[1], box[0], box[1], box[2] - box[0], box[3] - box[1]);
        };
    }

    // A smooth way through points of time: [ms, value, value, ...]
    function along(keys, t) {
        if (t <= keys[0][0]) return keys[0].slice(1);
        if (t >= keys[keys.length - 1][0]) return keys[keys.length - 1].slice(1);
        const i = keys.findIndex(([at]) => at > t) - 1, [one, two] = [keys[i], keys[i + 1]], gap = two[0] - one[0], k = (t - one[0]) / gap;
        const speed = (n, part) => (n <= 0 || n >= keys.length - 1 ? 0 : (keys[n + 1][part] - keys[n - 1][part]) / (keys[n + 1][0] - keys[n - 1][0]));
        return one.slice(1).map((from, n) => {
            const to = two[n + 1];
            return from * (2 * k ** 3 - 3 * k * k + 1) + to * (3 * k * k - 2 * k ** 3) + gap * (speed(i, n + 1) * (k ** 3 - 2 * k * k + k) + speed(i + 1, n + 1) * (k ** 3 - k * k));
        });
    }

    // ---------------- Outside ----------------
    function skyThings(stage, c, unit) {
        const {W, H, light} = stage, big = Math.round(Math.min(H * 0.2, W * 0.24)), wide = Math.round(big * 1.8), moon = stage.canvas(wide * 2 + 1, wide * 2 + 1), pen = stage.context(moon);
        pen.fillStyle = c.halo;  // Its light in the air around it
        for (let y = 0; y <= wide * 2; y += 1) for (let x = 0; x <= wide * 2; x += 1) if ((1.75 - Math.hypot(x - wide, y - wide) / big) * 0.5 > stage.dither(x, y)) pen.fillRect(x, y, 1, 1);
        c.moon.forEach((color, i) => {  // Rings of paper, the smallest on top. The sun has points.
            const r = big * [1, 0.86, 0.66][i], box = Math.ceil(big);
            const inside = (x, y) => { const [dx, dy] = [x - box, y - box], point = Math.abs(((Math.atan2(dy, dx) / RAD + 360) % 20) - 10) / 10; return Math.hypot(dx, dy) < r * (light && !i ? 0.92 + 0.08 * point : 1) + 0.3; };
            cut(pen, wide - box, wide - box, box * 2 + 1, box * 2 + 1, inside, [stage.mix(color, c.moon[0], 0.75), color, stage.mix(color, 'white', 0.6)]);
        });
        if (!light) for (const [x, y, r] of [[-0.42, -0.3, 0.17], [0.28, 0.34, 0.22], [-0.2, 0.42, 0.1], [0.46, -0.2, 0.12], [0.02, -0.56, 0.09]]) {  // Craters are holes in the upper sheets.
            const size = Math.max(1, Math.round(r * big));
            cut(pen, wide + Math.round(x * big) - size, wide + Math.round(y * big) - size, size * 2 + 1, size * 2 + 1, (i, row) => Math.hypot(i - size, row - size) < size + 0.3, ['#fffdf2', c.moon[0], stage.mix(c.moon[0], c.dim, 0.35)]);
        }
        const clouds = [[[8, 14, 6], [19, 10, 9], [32, 12, 8], [42, 15, 6]], [[6, 14, 5], [15, 11, 7], [25, 14, 5]], [[7, 15, 5], [17, 12, 8], [30, 9, 9], [43, 12, 8], [53, 15, 5]]].map((bumps) => {
            const [w, h] = [Math.round(64 * unit), Math.round(20 * unit)], art = stage.canvas(w, h), on = stage.context(art);
            const shape = (less, shift) => (x, y) => y < h - 1 && x >= 0 && bumps.some(([cx, cy, r]) => Math.hypot(x - (cx + shift) * unit, y - (cy + less) * unit) < (r - less * 0.6) * unit || (y > (cy + less) * unit && Math.abs(x - (cx + shift) * unit) < (r - less * 0.6) * unit));
            cut(on, 0, 0, w, h, shape(0, 0), [c.cloud[0], c.cloud[1], c.cloud[2]]);
            cut(on, 0, 0, w, h, shape(4, 2), [c.cloud[1], stage.mix(c.cloud[1], c.cloud[2], 0.6), 'white']);
            return layered(stage, stage.trim(art), c.cast);
        });
        return {moon, big: wide, clouds};
    }

    // Washing between two roofs
    const CLOTHES = {
        shirt: (x, y) => (y < 0.42 ? x > y * 0.12 && x < 1 - y * 0.12 && !(y < 0.12 && Math.abs(x - 0.5) < 0.14) : x > 0.24 && x < 0.76),
        towel: (x) => x > 0.14 && x < 0.86,
        socks: (x, y) => { const part = (x * 2) % 1; return (part > 0.2 && part < 0.62) || (y > 0.72 && part > 0.2 && part < 0.95); },
        trousers: (x, y) => x > 0.16 && x < 0.84 && !(y > 0.32 && Math.abs(x - 0.5) < 0.07),
    };
    function garment(stage, kind, w, h, color, c) {
        const art = stage.canvas(w, h), pen = stage.context(art);
        cut(pen, 0, 0, w, h, (x, y) => x >= 0 && y >= 0 && x < w && y < h && CLOTHES[kind]((x + 0.5) / w, (y + 0.5) / h), [stage.mix(color, c.shadow, 0.4), color, stage.mix(color, 'white', 0.45)]);
        return art;
    }

    // When each part begins, in milliseconds. Only one thing happens at a time: either the camera moves, or somebody does something.
    const [LEAP, FLAT, CORNERS, SIDES, CLOSE] = [240, 500, 770, 1000, 1220];
    const [POP, RISE, APEX, DECK, LOOK, GO, OUTSIDE] = [1470, 1570, 1770, 1940, 2000, 2470, 2870];
    const [MEET, TOUCH, PART, WAVE] = [3730, 3930, 4430, 4760];
    const [INSIDE, LAND, JUMP, DOWN] = [5600, 5960, 6030, 6420];
    const [LEAVE, RETURN] = [[2850, 3680], [5130, 5900]];  // When the camera goes through the window
    const TILT = 19;

    TradeShow.add('paper-plane', {
        title: 'Paper plane',
        cell: 4,
        length: 7000,
        rate: 60,

        async load(stage) {
            const {W, H, home, light, state, mine, theirs, random} = stage, {width: FW, height: FH} = stage.fine.canvas;
            const c = state.colors = light ? DAY : NIGHT, unit = Math.max(1, Math.round((H / 180) * 2) / 2);
            state.sky = stage.sky(c.sky.map((color, i) => [i / (c.sky.length - 1), color]), Math.round(H * 0.86), W);
            if (!light) {
                const pen = stage.context(state.sky);
                for (let i = 0; i < W * 0.24; i += 1) {
                    const [x, y] = [Math.floor(random() * W), Math.floor(random() ** 1.5 * H * 0.5)];
                    pen.fillStyle = i % 3 ? c.sky[5] : c.paper;
                    pen.fillRect(x, y, 1, 1);
                    if (i % 9 === 0) { pen.fillRect(x - 1, y, 3, 1); pen.fillRect(x, y - 1, 1, 3); }
                }
            }
            state.far = city(stage, W + 8, Math.round(H * 0.7), c.far, c.cast, {unit, size: 13, kinds: ['gable', 'long', 'gable', 'tower', 'long', 'gable', 'flat', 'long', 'gable', 'long', 'tower'], tops: [0.17, 0.2, 0.13, 0.05, 0.21, 0.1, 0.18, 0.15, 0.2, 0.12, 0.07, 0.19, 0.16]});
            state.mid = city(stage, W + 8, Math.round(H * 0.7), c.mid, c.cast, {unit, size: 20, kinds: ['long', 'gable', 'tower', 'long', 'flat', 'gable'], tops: [0.22, 0.14, 0.05, 0.24, 0.18, 0.15]});
            state.near = city(stage, W + 8, Math.round(H * 0.7), c.near, c.cast, {unit, size: 27, kinds: ['long', 'gable', 'long', 'flat', 'gable', 'long', 'tower'], tops: [0.2, 0.08, 0.26, 0.12, 0.2, 0.24, 0.02]});
            Object.assign(state, skyThings(stage, c, unit));
            // Washing hangs wherever a low house stands between two higher ones.
            const colors = [c.paper, c.books[0], c.books[2], c.books[1]], kinds = ['shirt', 'socks', 'towel', 'trousers', 'shirt', 'towel'];
            const {spots} = state.near, pen = stage.context(state.near.art), step = 9 * unit;
            for (let i = 0; i + 2 < spots.length; i += 1) {
                const [one, low, two] = [spots[i], spots[i + 1], spots[i + 2]], long = two.x - one.x;
                if (low.y - Math.max(one.y, two.y) < 7) continue;
                low.hung = true;
                for (let n = 0; n <= long; n += 1) {
                    const k = n / long, x = one.x + n, y = Math.round(one.y + (two.y - one.y) * k + 20 * unit * k * (1 - k)), which = Math.floor(n / step) + i;
                    pen.fillStyle = c.paper; pen.fillRect(x, y, 1, 1);
                    if (Math.floor(n % step) === 4 && k < 0.88 && k > 0.06) pen.drawImage(garment(stage, kinds[which % 6], Math.round(7 * unit), Math.round((7 + (which % 3)) * unit), colors[which % 4], c), x, y);
                }
                i += 3;
            }
            const cat = (eyes) => { const art = stage.canvas(13, 12), on = stage.context(art); CAT.forEach((row, y) => [...row].forEach((mark, x) => { if (mark !== '.') { on.fillStyle = mark === 'e' ? c.ink : x > 2 && CAT[y][x + 1] !== '#' ? c.cat[1] : c.cat[0]; on.fillRect(x + (mark === 'e' ? eyes : 0), y, 1, 1); } })); return art; };
            state.cats = {looks: [cat(-1), cat(0)], at: [0.24, 0.8].map((x) => state.near.spots.filter(({kind, hung}) => !hung && (kind === 'long' || kind === 'flat')).sort((one, two) => Math.abs(one.x - W * x) + one.y * 1.5 - Math.abs(two.x - W * x) - two.y * 1.5)[0])};
            state.room = room(stage, c, await Promise.all([25, 1, 133, 39, 54, 7, 143, 131, 94, 35, 152, 175].slice(0, W > 380 ? 12 : 6).map((number) => stage.sprite(number))));
            state.print = printer(stage);

            // The two sheets, and how large they are when they meet: as large as fits, in whole pixels if possible
            const [one, two] = [state.mine, state.theirs] = [sheetOf(stage, mine, c.planes[0], c), sheetOf(stage, theirs, c.planes[1], c)];
            const fits = Math.min((FW * 0.92) / (one.b + two.b), (FH * 0.42) / Math.max(mine.art.height * mine.unit * one.scale / 2, theirs.art.height * theirs.unit * two.scale / 2));
            const s = state.size = fits >= 2 ? 2 : Math.min(1, fits);
            const f = s >= 2 ? 1 : s * 0.72;  // How large it is when it waves
            Object.assign(one, cutouts(stage, mine, (mine.unit / 2) * one.scale, [1, s, f], c));
            Object.assign(two, cutouts(stage, theirs, (theirs.unit / 2) * two.scale, [1, s], c));

            // Their ways as points of time: x, y, size, yaw, climb, roll
            const cx = FW / 2, wide = state.room.wide * 2, deck = (sheet) => home.y * 2 - 8 - sheet.b * SEAT * DEEP, at = {x: cx + ((one.b - two.b) * s) / 2, y: FH * 0.6};
            const beside = (sheet, way, gap) => at.x + way * (sheet.b * SEAT * s + gap), narrow = (sheet, most) => Math.min(most, (wide * 1.35) / sheet.b);
            const gap = Math.min(13, FW * 0.03) * Math.max(1, s);
            const aside = W < 160 ? wide * 0.2 : 0;  // Past the lamp, in a narrow window
            const far = (share) => (share * Math.max(160, FW * 0.3)) / one.b;  // Far away, as large as can still be seen
            const [p, q] = [narrow(one, 0.55 * Math.max(1, FH / 400)), narrow(two, Math.min(1, s) * 0.92)];
            // It waves in front of the moon, over the head of the other one and to the right of it, so that neither hides the other.
            const [tall, broad] = ['height', 'width'].map((side) => (mon, sheet, size) => (mon.art[side] * mon.unit * sheet.scale * size) / 2), under = {x: cx - FW * 0.04, y: at.y + FH * 0.055};
            const high = Math.max(tall(mine, one, f) + 16, Math.min(FH * 0.27 + tall(mine, one, f) * 0.5, under.y - tall(theirs, two, s) - 10));
            const right = Math.min(FW - one.b * SEAT * f - 6, Math.max(cx + FW * 0.05, under.x + broad(theirs, two, s) * 0.5 + one.b * 0.22 * f));
            state.mineWay = [
                [GO, cx, deck(one), 1, 270, 0, -8], [GO + 130, cx + one.b * 0.05, deck(one) + 3, 1, 270, 7, -8], [OUTSIDE - 60, cx - wide * 0.04 + aside, FH * 0.58, stage.lerp(1, p, 0.72), 288, 12, -10],
                [OUTSIDE + 120, cx - wide * 0.17 + aside, FH * 0.47, p, 312, 9, 6], [3220, Math.max(cx - FW * 0.27, one.b * p * 0.4), FH * 0.46, Math.min(p, s * 0.6), 356, 5, 24], [3430, beside(one, -1, FW * 0.045), FH * 0.53, s * 0.74, 410, 3, 24],
                [MEET, beside(one, -1, gap), at.y, s, 441, 1, 11], [TOUCH, beside(one, -1, -1), at.y, s, 443, 0, 10], [PART, beside(one, -1, 3), at.y, s, 443, 0, 10],
                [PART + 170, stage.lerp(beside(one, -1, 0), right, 0.3), stage.lerp(at.y, high, 0.68), stage.lerp(s, f, 0.5), 438, 20, 13], [WAVE, right, high, f, 434, 6, 6], [WAVE + 400, right + FW * 0.02, high - 3, f, 432, 5, 6],
                [5500, cx + Math.min(FW * 0.3, wide * 0.6), FH * 0.24, Math.min(f * 0.9, far(0.42)), 416, 10, 2], [5900, cx + wide * 0.57, FH * 0.22, Math.min(f * 0.82, far(0.31)), 380, 8, -10],
                [6500, cx + wide * 0.56, FH * 0.19, far(0.26), 322, 6, -14], [8600, cx + wide * 0.24, FH * 0.17, far(0.23), 288, 3, -10], [12600, cx - wide * 0.4, FH * 0.24, far(0.19), 272, 0, -8], [16800, cx - wide * 1.3, FH * 0.3, far(0.16), 268, -3, -8],
            ];
            state.theirsWay = [
                [3060, FW + two.b * s * 0.8, FH * 0.36, s * 0.62, 256, -2, -10], [3390, beside(two, 1, FW * 0.13), FH * 0.5, s * 0.86, 256, -3, -12],
                [MEET, beside(two, 1, gap), at.y, s, 268, 1, -13], [TOUCH, beside(two, 1, -1), at.y, s, 272, 0, -12], [PART, beside(two, 1, 3), at.y, s, 272, 0, -12],
                [PART + 110, beside(two, 1, 0), at.y + 2, s, 270, 0, -13], [WAVE + 60, under.x, under.y, s, 264, -1, -16], [WAVE + 400, under.x - FW * 0.01, under.y, s * 0.98, 262, -1, -15], [INSIDE - 20, cx - wide * 0.02 + aside, FH * 0.56, q, 248, -2, -15], [INSIDE + 190, cx + wide * 0.05, FH * 0.59, stage.lerp(q, 1, 0.55), 256, 2, -12],
                [LAND - 80, cx + two.b * 0.1, deck(two) + 7, 1, 268, 3, -9], [LAND, cx, deck(two) + 9, 1, 270, 0, -8],  // It touches the desk and slides to a stop.
            ];
            Object.assign(state, {deck, at, visit: [[0, cx + wide * 1.4, FH * 0.32, far(0.13), 274, 2, -8], [5000, cx + wide * 0.5, FH * 0.24, far(0.16), 276, 2, -9], [10000, cx - wide * 0.3, FH * 0.16, far(0.16), 274, 1, -9], [15000, cx - wide * 1.3, FH * 0.24, far(0.13), 268, -2, -8]]});
        },

        // `up`: how far the camera is out of the window, above the roofs. look: where the cats look
        outside(stage, time, up, look) {
            const {g, W, H, state} = stage, c = state.colors, lift = Math.round(up * H * 0.03);
            g.drawImage(state.sky, 0, 0);
            const moon = {x: Math.round(W / 2), y: Math.round(H * 0.27)};
            g.drawImage(state.moon, moon.x - state.big, moon.y - state.big);
            for (const [x, y, kind, near, slow] of W < 160 ? [[0.02, 0.15, 1, 1.6, 0], [0.98, 0.36, 1, 1.2, 2]] : [[0.1, 0.17, 2, 1.6, 0], [0.27, 0.36, 1, 1, 1], [0.76, 0.33, 0, 1.2, 2], [0.92, 0.13, 2, 1.9, 3]]) {
                const art = state.clouds[kind], left = Math.round(W * x - art.width / 2), top = Math.round(H * y + lift * near + Math.sin(time / 1500 + slow) * 1.4);
                g.drawImage(art, left, top);
            }
            for (const [part, base, sink] of [[state.far, 0.34, 0.25], [state.mid, 0.4, 0.29], [state.near, 0.46, 0.34]]) {
                const y = Math.round(H * (base + up * sink));
                if (part === state.near) for (const spot of part.spots) {  // Smoke is a ribbon of paper that curls.
                    if (!spot.smoke || spot.left % 3) continue;
                    for (let i = 0; i < 26; i += 1) {
                        const wide = Math.round(0.6 + Math.sin((i / 26) * Math.PI) * 2.6), left = spot.smoke.x + Math.round(Math.sin(i * 0.3 - time / 800 + spot.x) * i * 0.13 + i * 0.12 - wide / 2);
                        for (const [from, color] of [[-1, c.smoke[0]], [0, c.smoke[1]], [Math.max(0, wide - 1), c.smoke[2]]]) { g.fillStyle = color; g.fillRect(left + from, y + spot.smoke.y - i + 3, from < 0 || from ? 1 : wide, 1); }
                    }
                }
                g.drawImage(part.art, 0, y);
                if (part === state.near) for (const spot of state.cats.at) if (spot) g.drawImage(state.cats.looks[look < spot.x ? 0 : 1], spot.x - 6, spot.y + y - 12);
            }
        },

        // The room, in front of what flies outside, seen through a camera that goes out of the window when `near` grows
        inside(stage, time, near, wind) {
            const {fine, W, H, state} = stage, {wall, desk, middle, wide, top, eye, close, drop, now, cloth} = state.room, c = state.colors;
            if (near >= state.room.near) return;
            const pen = now.getContext('2d'), show = (art, k, down = 0) => fine.drawImage(art, Math.round(2 * middle * (1 - k)), Math.round(2 * eye * (1 - k) + 2 * down), Math.round(2 * W * k), Math.round(2 * H * k));
            const out = (near - 1) / (state.room.near - 1);
            pen.clearRect(0, 0, W, H);
            pen.drawImage(wall, 0, 0);
            const rod = top - 6, over = W < 160 ? 1 : 6;
            for (let i = 0; i < 2; i += 1) for (const part of [0, 8, 16]) for (let row = 0; row < cloth.height; row += 1) {
                const k = Math.max(0, row + part / 2 - 6) / cloth.height, sway = Math.round((k ** 1.6) * (1.6 * Math.sin(time / 900 - k * 3 + i) + wind * (8 + 1.5 * Math.sin(time / 150 - k * 6 + i))));
                pen.drawImage(cloth, part, row, 9, 1, middle + part + (i ? wide - over + sway : over - wide - 24 - sway), rod + row, 9, 1);
            }
            pen.fillStyle = c.frame[0]; pen.fillRect(middle - wide - 24, rod - 2, wide * 2 + 49, 3);
            pen.fillStyle = c.frame[2]; pen.fillRect(middle - wide - 24, rod - 2, wide * 2 + 49, 1);
            for (const x of [middle - wide - 27, middle + wide + 24]) { pen.fillStyle = c.frame[1]; pen.fillRect(x, rod - 3, 4, 5); pen.fillStyle = c.frame[2]; pen.fillRect(x + 1, rod - 3, 3, 1); }
            show(now, near);
            show(desk, stage.lerp(1, close, out), out * drop);
        },

        // A flat shadow in dots: on the desk, on the sheet, or on the wings
        shade(stage, x, y, width, height, color) {
            if (width < 9) return;
            for (let dy = -height; dy <= height; dy += 1) for (let dx = -Math.round(width / 2); dx <= width / 2; dx += 1) if ((dx / (width / 2)) ** 2 + (dy / (height + 0.5)) ** 2 < 1 && (dx + dy) & 1) stage.dot(Math.round(x / 2) * 2 + dx * 2, Math.round(y / 2) * 2 + dy * 2, color, 2, 2, stage.fine);
        },

        // The cut-out on its feet at x, y (fine pixels). face: 1 as in its picture, -1 mirrored, and between them it turns.
        figure({fine}, art, x, y, {face = 1, high = 1, wide = 1} = {}) {
            const [w, h] = [Math.round(art.width * wide * Math.abs(face)), Math.round(art.height * high)];
            if (w < 1 || h < 1) return;
            fine.save();
            fine.translate(Math.round(x), Math.round(y) + 1);
            if (face < 0) fine.scale(-1, 1);
            fine.drawImage(art, -Math.round(w / 2), -h, w, h);
            fine.restore();
        },

        // Dust where somebody lands: a small cloud on both sides that rolls away from the middle, rises, and gets smaller
        puff(stage, x, y, k, from, to) {
            if (k <= 0 || k >= 1) return;
            const {paper, dim} = stage.state.colors, shade = stage.mix(paper, dim, 0.42), r = 4.2 * Math.min(1, 0.55 + k * 2) * (1 - k) ** 0.55;
            for (const way of [-1, 1]) {
                const [cx, cy] = [Math.round(x / 2 + (way * stage.lerp(from, to, stage.ease.out3(k))) / 2), Math.round(y / 2 - r * 0.5 - k * 3)];
                const inside = (dx, dy) => [[0, 0, 1], [1.05, 0.35, 0.68], [-1, 0.5, 0.52]].some(([u, v, size]) => Math.hypot(dx * way - u * r, dy - v * r) < size * r);
                for (let dy = -5; dy <= 6; dy += 1) for (let dx = -9; dx <= 9; dx += 1) if (inside(dx, dy)) stage.dot((cx + dx) * 2, (cy + dy) * 2, inside(dx - 1, dy) && inside(dx, dy + 1) ? paper : shade, 2, 2, stage.fine);
            }
        },

        // A plane with its rider. `up` lifts the rider, `dip` pushes the plane down.
        flying(stage, sheet, way, time, {face = 1, high = 1, wide = 1, up = 0, dip = 0} = {}) {
            const [x, y, size, yaw, climb, roll] = way, pose = {x, y: y + dip, size, yaw, climb, roll, tilt: TILT}, art = sheet.cut(size);
            stage.state.print(sheet, pose, PLANE);
            if (size > 0.4 && high > 0) this.shade(stage, x, y + dip, art.width * 0.24, 1, sheet.dark);
            this.figure(stage, art, x, y + dip - up, {face, high, wide});
        },

        // The open sheet in the room. k: 0 = it lies on the desk, 1 = it stands up and faces us
        open(stage, sheet, k) {
            const {home} = stage, {a, b} = sheet, roll = (TILT - 90) * k;
            const edge = stage.lerp(home.y * 2 + a * Math.sin(TILT * RAD), home.y * 2 + 4, k);
            return {x: home.x * 2 + b * (SEAT - 0.5), y: edge - a * Math.sin((TILT - roll) * RAD), size: 1, yaw: 270, climb: 0, roll, tilt: TILT};
        },
        // On its way from that to the plane that floats over the desk, and back
        closing(stage, sheet, k) {
            const {lerp, home} = stage, from = this.open(stage, sheet, 1);
            return {...from, x: lerp(from.x, home.x * 2, k), y: lerp(from.y, stage.state.deck(sheet), k), roll: lerp(from.roll, -8, k)};
        },

        play(stage, t) {
            const {home, state, ease, span, lerp, mine, theirs, clamp} = stage, {print, room: {near}} = state, [one, two] = [state.mine, state.theirs];
            const slow = (k) => (1 - Math.cos(k * Math.PI)) / 2, hop = (from, to) => Math.sin(span(t, from, to) * Math.PI), bend = (from, to) => ease.inOut(span(t, from, to));
            const camera = slow(span(t, ...LEAVE)) - slow(span(t, ...RETURN)), zoom = 1 + (near - 1) * slow(span(t, LEAVE[0], LEAVE[1])) - (near - 1) * slow(span(t, ...RETURN));
            const wind = hop(LEAP, 1100) * 0.5 + hop(GO + 60, GO + 900) + hop(INSIDE - 200, LAND + 260);
            const ours = t >= GO && along(state.mineWay, t), other = t > 3060 && t < LAND && along(state.theirsWay, t);
            const bob = Math.sin(t / 210) * 1.5 * span(t, MEET - 300, MEET) * (1 - span(t, WAVE + 380, WAVE + 580));  // The air carries them.
            const thin = (k) => (Math.abs(k) < 0.5 ? (k < 0 ? -0.5 : 0.5) : k);  // Whoever turns is a sheet of paper, but never so thin that it is gone.
            if (ours) {  // The plane rocks its wings twice, as pilots say goodbye.
                ours[1] += bob;
                ours[5] += Math.sin(span(t, WAVE, WAVE + 400) * Math.PI * 4) * 21 * hop(WAVE - 80, WAVE + 480);
            }
            if (other) other[1] -= bob;
            this.outside(stage, t, camera, ((t < PART ? ours : other) || [home.x * 2])[0] / 2);

            const flyOurs = () => {  // It looks where it flies, and back once more when it waves.
                const back = 1 - 2 * (bend(WAVE - 40, WAVE + 60) - bend(WAVE + 350, WAVE + 450)), face = thin(clamp(Math.cos((ours[3] - 270) * RAD) * 4, -1, 1) * back);
                const greet = hop(TOUCH + 90, TOUCH + 310) + hop(WAVE + 90, WAVE + 310), down = hop(TOUCH + 310, TOUCH + 430) + hop(WAVE + 310, WAVE + 420);
                this.flying(stage, one, ours, t, {face, up: greet * 10 * ours[2], dip: down * 3, high: 1 - down * 0.08});
            };
            const flyOther = () => {
                const greet = hop(TOUCH + 290, TOUCH + 510), down = hop(TOUCH + 510, TOUCH + 630);
                this.flying(stage, two, other, t, {up: greet * 9 * other[2], dip: down * 3, high: 1 - down * 0.08});
            };
            // Whoever is farther away comes first, and the room is in front of both while they are outside.
            if (ours && t >= OUTSIDE && (t < MEET || t >= PART)) flyOurs();
            if (other && t < INSIDE) flyOther();
            if (ours && t >= MEET && t < PART) flyOurs();
            if (t > TOUCH && t < TOUCH + 360) {  // Their noses touch: a small ring of light
                const k = span(t, TOUCH, TOUCH + 360), r = (8 + ease.out(k) * 17) * Math.max(1, state.size);
                for (let i = 0; i < 10; i += 1) { const angle = (i * 36 + 18) * RAD, size = k < 0.55 ? 2 : 1; for (let n = 0; n < (k > 0.2 && k < 0.7 ? 3 : 1); n += 1) stage.dot(state.at.x / 2 + Math.cos(angle) * (r - n * 2) / 1.4, state.at.y / 2 + (bob / 2) + Math.sin(angle) * (r - n * 2) / 1.4, state.colors.paper, size, size, stage.front); }
            }
            this.inside(stage, t, zoom, wind);

            if (t < GO) {
                // It stands on the sheet, leaps, and the paper swings up and catches it as a drawing.
                const swing = span(t, LEAP + 50, FLAT + 60), air = span(t, LEAP, FLAT), drain = span(t, FLAT + 10, FLAT + 140), close = bend(CLOSE, CLOSE + 260);
                // Something in the closed plane pushes its wings apart, and out it comes.
                const push = hop(POP, POP + 90) * 0.5 + hop(POP + 60, RISE + 150);
                const fold = {corners: [bend(CORNERS + 60, CORNERS + 270), bend(CORNERS, CORNERS + 210)], sides: [bend(SIDES + 60, SIDES + 260), bend(SIDES, SIDES + 200)], plane: close - push * 0.2};
                const land = hop(LEAP + 190, FLAT + 140), hello = hop(LOOK + 120, LOOK + 330), thud = hop(DECK, DECK + 130) + hop(LOOK + 330, LOOK + 450) * 0.8;
                if (close > 0.5) this.shade(stage, home.x * 2, home.y * 2 + 5, one.b * 0.4, 2, state.colors.shadow);
                const pose = close > 0 ? this.closing(stage, one, close) : this.open(stage, one, ease.back(swing));
                if (air >= 1 && close <= 0) pose.roll += land * 5;
                pose.y += close * Math.sin(clamp(t - DECK, 0, 900) / 150) * 1.2 + thud * 4 + push * 3;
                print(one, pose, fold, air < 1 || t >= RISE ? {} : {upper: one.drawn, lower: one.colored, cut: drain * 1.1});
                if (air < 1) {
                    const crouch = hop(LEAP - 130, LEAP + 20) * 0.13, up = Math.sin(air * Math.PI) * 11, feet = home.y + 2 - one.foot / 2;
                    if (swing < 0.1) this.shade(stage, home.x * 2, home.y * 2, mine.w * 0.4 * (1 - air), 2, stage.mix(state.colors.paper, state.colors.dim, 0.55));
                    stage.pokemon(mine, home.x, lerp(home.y, feet, air) - up, {scale: lerp(1, one.scale, air), high: 1 - crouch, wide: 1 + crouch});
                }
                if (t >= RISE) {
                    // The drawing jumps out of the fold, hangs in the air while its colors come back, and lands on the wings.
                    const art = one.cut(1), top = Math.max(6, Math.min(Math.max(24, art.height * 0.3), pose.y - art.height - 6)), fast = span(t, RISE, RISE + 60) * (1 - span(t, RISE + 80, APEX));
                    const up = t < APEX ? lerp(-art.height - 4, top, ease.out(span(t, RISE, APEX))) : top * (1 - ease.in(span(t, APEX, DECK)));
                    const face = thin(1 - 2 * (bend(LOOK, LOOK + 120) - bend(LOOK + 360, LOOK + 480)));
                    if (up > -8) this.shade(stage, pose.x, pose.y, art.width * 0.24 * (1 - (0.5 * Math.max(0, up)) / top), 1, one.dark);
                    stage.fine.save();
                    stage.fine.beginPath(); stage.fine.rect(0, 0, stage.fine.canvas.width, up < 0 ? Math.round(pose.y) + 1 : stage.fine.canvas.height); stage.fine.clip();  // What is still in the fold can't be seen.
                    this.figure(stage, t < APEX + 90 ? one.waking(span(t, APEX - 70, APEX + 80) * 1.2 - 0.1) : art, pose.x, pose.y - up - hello * 14, {face, high: 1 + fast * 0.1 - thud * 0.11, wide: 1 - fast * 0.07 + thud * 0.07});
                    stage.fine.restore();
                    this.puff(stage, pose.x, pose.y + 2, span(t, DECK - 10, DECK + 380), art.width * 0.36, art.width * 0.5 + 16);
                }
            } else if (t < OUTSIDE) {
                this.shade(stage, ours[0], home.y * 2 + 5 - span(t, GO, OUTSIDE) * 18, one.b * 0.4 * (1 - span(t, GO + 80, OUTSIDE)), 2, state.colors.shadow);
                flyOurs();
            }
            if (other && t >= INSIDE) {
                this.shade(stage, other[0], home.y * 2 + 5 - (1 - span(t, INSIDE, LAND)) * 18, two.b * 0.4 * span(t, INSIDE + 100, LAND), 2, state.colors.shadow);
                flyOther();
            }
            if (t >= LAND) {
                // It hops up, and under it the plane lies down and opens, flap by flap, until it is a sheet again. There it lands.
                const flat = (from, left) => 1 - (1 - left) * bend(from, from + 180), close = flat(JUMP - 10, 0), flutter = (i) => hop(DOWN + i * 30, DOWN + 260 + i * 30) * 0.07;
                const fold = {plane: close, sides: [flat(JUMP + 100, 0.01), flat(JUMP + 130, 0.01)], corners: [flat(JUMP + 190, 0.03) + flutter(0), flat(JUMP + 220, 0.03) + flutter(1)]};
                const lies = this.open(stage, two, 0), seat = state.deck(two) + 9, pose = {...lies, x: lerp(lies.x, home.x * 2, close), y: lerp(lies.y, seat, close), roll: -8 * close};
                if (close > 0) this.shade(stage, home.x * 2, home.y * 2 + 5, two.b * 0.4, 2, state.colors.shadow);
                this.puff(stage, home.x * 2, home.y * 2 + 8, span(t, DOWN - 10, DOWN + 420), two.b * 0.46, two.b * 0.6 + 8);  // From under the sheet
                print(two, pose, fold);
                const out = span(t, JUMP, DOWN), last = theirs.isBall ? 0.5 : 1, art = two.cut(1), top = Math.max(12, Math.min(46, seat - art.height - 6)), feet = lerp(seat, home.y * 2, out) - top * 4 * out * (1 - out);
                const squash = hop(LAND, JUMP + 20) * 0.1 + hop(DOWN, DOWN + 190) * 0.13, shape = {high: 1 - squash, wide: 1 + squash};
                if (out > 0.6) this.shade(stage, home.x * 2, home.y * 2, theirs.w * last * 0.4 * out, 2, stage.mix(state.colors.paper, state.colors.dim, 0.55));
                if (out < 0.5) this.figure(stage, art, home.x * 2, feet, shape);  // At the top it leaves the paper behind, also its rim.
                else stage.pokemon(theirs, home.x, feet / 2, {scale: lerp(two.scale, last, (out - 0.5) * 2), ...shape});
            }
        },

        // The desk in the evening. The curtains move, smoke rises, and far away the plane flies on, across the moon.
        rest(stage, t) {
            const {state, home, theirs} = stage, time = 7000 + t, way = time < 20000 ? along(state.mineWay, time) : along(state.visit, (time - 20000) % 24000);
            this.outside(stage, time, 0, way[0] / 2);
            this.flying(stage, state.mine, way, time);
            this.inside(stage, time, 1, 0);
            const breeze = (i) => 0.03 + Math.max(0, Math.sin(t / 900 + i * 0.7)) * 0.03 * Math.min(1, t / 1500);
            state.print(state.theirs, this.open(stage, state.theirs, 0), {plane: 0, sides: [0.01, 0.01], corners: [breeze(0), breeze(1)]});
            this.shade(stage, home.x * 2, home.y * 2, theirs.w * (theirs.isBall ? 0.5 : 1) * 0.4, 2, stage.mix(state.colors.paper, state.colors.dim, 0.55));
        },

        still(stage) { this.rest(stage, 0); },
    });
})();
