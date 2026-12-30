// Through the deep: the player's Pokémon dives off a rock in the sea and sinks in a bubble of air, past
// a reef and a school of fish, into the dark. There it meets the bubble of the partner's, and their light
// shows who lay around them all along: a whale, which opens its eye. It takes the one on its brow and swims
// off with it, and its breath lifts the other up through all the blues, out of the water and onto the rock.
(() => {
    'use strict';

    const DAY = {
        sky: ['#2b83dc', '#4fa3ec', '#86c8f7', '#c2e8fb', '#f2fbf0'], sea: ['#1f8fcf', '#27aedb', '#45cbd9', '#7fe6da'],
        water: [[0, '#6be6d8'], [0.1, '#33c9d4'], [0.26, '#1b9ecb'], [0.44, '#1673b4'], [0.6, '#124c90'], [0.76, '#0b2d5c'], [1, '#051428']],
        rock: ['#3d3547', '#66575f', '#94807a', '#c7b094', '#f1e0b8'], cap: ['#c9ea74', '#7fc455', '#4b9150'],
        spray: ['#1b9ecb', '#5fd8e6', '#b9f6f2'], foam: '#ffffff', shine: '#eafff4', ray: '#d6fff0',
        cloud: ['#ffffff', '#e3f3fd', '#b9dcf3'], lamp: '#fff6c9', leaf: ['#1e5f4a', '#2f8a4d', '#7cc95a'], isle: ['#2c6d74', '#4a9a78', '#e9d9a6'],
        far: ['#1f5a94', '#3f8cc6', '#c8ecfb'],
    };
    const NIGHT = {
        sky: ['#030b18', '#06192b', '#0a2f43', '#125060', '#2c8583'], sea: ['#1c6a78', '#125a70', '#13758a', '#2fb8b4'],
        water: [[0, '#43e0c8'], [0.1, '#1fa9ae'], [0.26, '#13758f'], [0.44, '#0d5073'], [0.6, '#093454'], [0.76, '#062038'], [1, '#030d1a']],
        rock: ['#0a1a2a', '#14324a', '#28536b', '#508596', '#a6d6cf'], cap: ['#93dcb4', '#3f9284', '#1d5a5e'],
        spray: ['#0f7f92', '#3fcfc4', '#a2f7e4'], foam: '#e6fff6', shine: '#8dffe6', ray: '#8ff5e4',
        cloud: ['#4f98a0', '#1e5a6c', '#103c50'], lamp: '#fbf6da', leaf: ['#123f4e', '#1d6a62', '#3fae86'], isle: ['#0a3040', '#17525c', '#3c8f8c'],
        far: ['#07293c', '#125066', '#8fe9d6'],
    };
    // The whale and the water around it, from no light to much. It is as dark as this at any time of day.
    const SKIN = ['#04101f', '#082038', '#0d3557', '#17527c', '#2b7aa6', '#62b4d0'], BELLY = ['#06182a', '#14344c', '#2f5d74', '#5c8d9c', '#9cc3c0', '#e2ead0'];
    const DEEP = [[0, '#0a3350'], [0.3, '#07223a'], [0.7, '#041325'], [1, '#020a16']];
    // When each part begins, in milliseconds
    const [HOP, LEAP, DIVE, COME, TOUCH, WAKE, SETTLE, PUFF, GO, BREAK, LAND] = [130, 690, 1080, 2210, 2700, 2890, 3640, 3860, 3940, 5580, 6060];
    const [SINK, DEEPEST, LIFT, CALM] = [860, 2560, 4150, 5990];  // And the two moves of the camera
    const LENGTH = 6500;  // As `length` below
    const FISH = ['..ttt....', '.bbbbb..t', 'bebsssbtt', '.wwwww..t', '..ww.....'];

    const hash = (x, y = 0) => { const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return n - Math.floor(n); };
    const noise = (x, salt) => { const i = Math.floor(x), k = x - i, s = k * k * (3 - 2 * k); return hash(i, salt) * (1 - s) + hash(i + 1, salt) * s; };
    // From 0 to 1 at an even speed, but slow in over the share `a` and slow out over the share `b`
    const glide = (k, a, b) => { const v = 1 / (1 - a / 2 - b / 2); return k < a ? (v * k * k) / (2 * a) : k < 1 - b ? v * (k - a / 2) : 1 - (v * (1 - k) ** 2) / (2 * b); };

    // A canvas whose every cell gets the color [r, g, b] that `color` returns for it, or none
    function paint(stage, width, height, color) {
        const target = stage.canvas(width, height), pen = target.getContext('2d'), picture = pen.createImageData(target.width, target.height);
        for (let y = 0, n = 0; y < target.height; y += 1) for (let x = 0; x < target.width; x += 1, n += 4) {
            const found = color(x, y);
            if (found) { [picture.data[n], picture.data[n + 1], picture.data[n + 2]] = found; picture.data[n + 3] = 255; }
        }
        pen.putImageData(picture, 0, 0);
        return target;
    }

    // Which cells a drawn shape covers, without half ones at its edge
    function shape(stage, width, height, draw) {
        const target = stage.canvas(width, height), pen = target.getContext('2d', {willReadFrequently: true});
        draw(pen);
        const {data} = pen.getImageData(0, 0, target.width, target.height);
        return (x, y) => x >= 0 && y >= 0 && x < target.width && y < target.height && data[(y * target.width + x) * 4 + 3] > 127;
    }

    // Light around something, in dots that get fewer
    const halo = (stage, radius, color, strength = 0.7, inner = 0) => {
        const rgb = stage.rgb(color), size = Math.ceil(radius) * 2 + 1;
        return paint(stage, size, size, (x, y) => {
            const far = Math.hypot(x - radius, y - radius);
            return far < radius && far >= inner && strength * (1 - (far - inner) / (radius - inner)) ** 1.5 > stage.dither(x, y) ? rgb : null;
        });
    };

    // ---------------- What is painted once ----------------
    // The color of the water at a depth, and of something that is `share` in it
    function waterAt(stage, depth) {
        const {colors, deep} = stage.state, at = stage.clamp(depth / deep);
        let i = 0;
        while (i < colors.water.length - 2 && at > colors.water[i + 1][0]) i += 1;
        const [[from, one], [to, two]] = [colors.water[i], colors.water[i + 1]];
        return stage.rgb(stage.mix(one, two, (at - from) / (to - from)));
    }

    // Stone in planes, some to the light and some away from it, which the water takes more and more of
    function paintReef(stage) {
        const {W, H, state, dither, lerp, clamp} = stage, {colors, line, top, stand} = state, high = Math.ceil(H * 1.3);
        const middle = stage.home.x, from = top - 4;
        // Is there stone at x, d cells below the surface?
        const stone = (x, d) => {
            const y = d + line, off = Math.abs(x - middle);
            if (y < top + Math.max(0, off - stand * 0.72) * 0.22) return false;
            const side = d < 0 ? (y - top) * 0.8 : 8 + noise(d / 9, 5) * 9 * Math.min(1, d / 14) + d * 0.3;
            if (d < H * (0.4 - 0.17 * (off / (stand + side)) ** 2 + 0.05 * noise(x / 7, 11)) && off < stand + side + noise(y / 3, x > middle ? 5 : 6) * 2.5 - 2) return true;
            const edge = lerp(middle - stand - 6, W * 1.06, clamp((d - H * 0.24) / (H * 0.6))) + ((noise(d / 21, 2) - 0.4) * 34 + noise(d / 5, 9) * 5) * Math.min(1, d / (H * 0.4));
            if (x > edge && (d >= H * 0.34 || (x > middle && d > H * (0.13 + 0.1 * noise(x / 26, 3)) + noise(x / 6, 8) * 4))) return true;
            const left = W * 0.24 * Math.max(0, Math.sin(clamp((d - H * 0.36) / (H * 0.6)) * Math.PI)) ** 0.6 + (noise(d / 17, 3) - 0.4) * 20 - 6;
            return d > H * (0.38 + 0.1 * noise(x / 18, 6)) && x < left;
        };
        const tones = [...Array(40).keys()].map((i) => {
            const at = (i / 39) * high, water = `rgb(${waterAt(stage, at).join()})`, haze = Math.min(1, 0.26 + (at / H) * 0.62);
            return colors.rock.map((color) => stage.rgb(stage.mix(color, water, haze)));
        });
        const dry = colors.rock.map(stage.rgb), cap = colors.cap.map(stage.rgb);
        const reef = paint(stage, W, high, (x, row) => {
            const d = row + from - line;
            if (!stone(x, d)) return null;
            const deepIn = [1, 2, 3, 4, 5].find((up) => !stone(x, d - up)) || 9;
            if (d < -3 && deepIn <= 2 + Math.floor(hash(x >> 1, 4) * 3)) return cap[deepIn === 1 ? 0 : deepIn === 2 ? 1 : 2];
            // The nearest of many points spread out unevenly says which plane this cell is on.
            const [wx, wy] = [x + noise(row / 7, 21) * 9, row + noise(x / 9, 22) * 7], [gx, gy] = [Math.floor(wx / 21), Math.floor(wy / 15)];
            let [near, second, mark, turn, dx, dy] = [99, 99, 0, 0, 0, 0];
            for (let i = gx - 1; i <= gx + 1; i += 1) for (let j = gy - 1; j <= gy + 1; j += 1) {
                const [ox, oy] = [wx - (i + hash(i, j)) * 21, (wy - (j + hash(j, i + 50)) * 15) * 1.35], far = Math.hypot(ox, oy);
                if (far < near) { second = near; near = far; mark = hash(i * 3 + 1, j * 7 + 2); turn = hash(i, j + 90); [dx, dy] = [ox, oy]; } else if (far < second) second = far;
            }
            const plane = dx * Math.cos(turn * 2.2 + 0.2) + dy * Math.sin(turn * 2.2 + 0.2);
            let light = 0.3 + 0.24 * mark + (plane < 0 ? 0.17 : -0.1) + (noise(x / 34, 30) * noise(row / 27, 31) - 0.25) * 0.5;
            if (second - near < 1 && turn > 0.35) light -= 0.2;
            if (deepIn === 1) light += 0.42; else if (deepIn < 4) light += 0.2;
            if (!stone(x - 1, d) || !stone(x - 2, d)) light += 0.16; else if (!stone(x + 1, d) || !stone(x + 3, d)) light -= 0.24;
            if (d > -4 && d < 3) light -= 0.14;  // Wet
            const tone = Math.floor(clamp(light + (dither(x, row) - 0.5) * 0.16, 0, 0.99) * 5);
            return d < 0 ? dry[tone] : tones[Math.min(39, Math.floor((d / high) * 39 + dither(x + 2, row) * 0.9))][tone];
        });
        const pen = stage.context(reef);
        for (let x = middle - stand; x < middle + stand; x += 1) if (hash(x, 17) > 0.62) {  // Tufts
            const y = [1, 2, 3, 4, 5, 6].find((row) => stone(x, row + from - line)) || 4, long = 1 + Math.floor(hash(x, 18) * 2.4);
            stage.dot(x, y - long, colors.cap[hash(x, 19) > 0.5 ? 0 : 1], 1, long, pen);
        }
        // Coral wherever the stone has a flat top
        const paints = ['#ff7d6e', '#ffb14e', '#f2d06b', '#ff6f91', stage.mine.color, stage.theirs.color];
        for (let x = 4, i = 0; x < W - 4; x += 5 + Math.floor(hash(x, 7) * 9), i += 1) for (let d = Math.round(H * 0.09); d < H * 0.9; d += 1) {
            if (!stone(x, d) || stone(x, d - 1) || !stone(x - 3, d + 2) || !stone(x + 3, d + 2)) continue;
            coral(stage, pen, x, d + line - from + 1, i, 5 + Math.floor(hash(x, d) * 6 + H / 60), [1.3, 1, 0.62].map((k) => {
                const base = stage.mix(paints[(i * 5 + d) % paints.length], k > 1 ? 'white' : 'black', Math.abs(k - 1));
                return stage.mix(base, `rgb(${waterAt(stage, d).join()})`, Math.min(0.97, 0.06 + (d / H) * 0.85));
            }));
        }
        return {reef, from};
    }

    // One of three kinds of coral with its foot at x, y. `tones` are light, middle and dark.
    function coral(stage, pen, x, y, kind, size, tones) {
        const dot = (color, dx, dy, width = 1, height = 1) => { pen.fillStyle = color; pen.fillRect(Math.round(x + dx), Math.round(y + dy), width, height); };
        if (kind % 3 === 0) {  // Round, with furrows
            for (let dy = -size; dy <= 0; dy += 1) for (let dx = -size; dx <= size; dx += 1) {
                const far = Math.hypot(dx / 1.15, dy);
                if (far > size - 0.4) continue;
                dot(tones[far > size - 1.5 && dx > -size * 0.3 ? 2 : (dx + dy * 1.4 < -size * 0.8 ? 0 : 1) + (Math.sin(far * 2.1 + Math.atan2(dy, dx) * 3) > 0.75 ? 1 : 0)], dx, dy);
            }
        } else if (kind % 3 === 1) {  // Branches
            const grow = (bx, by, angle, long, thick) => {
                for (let i = 0; i < long; i += 0.7) {
                    const [px, py] = [bx + Math.cos(angle) * i, by + Math.sin(angle) * i];
                    dot(tones[2], px + 1, py, thick, 1); dot(tones[1], px, py, thick, 1); dot(tones[0], px, py);
                }
                const [ex, ey] = [bx + Math.cos(angle) * long, by + Math.sin(angle) * long];
                if (long > 3) for (const turn of [-0.55, 0.5]) grow(ex, ey, angle + turn, long * 0.72, Math.max(1, thick - 1)); else dot(tones[0], ex, ey - 1, 2, 2);
            };
            grow(0, 0, -Math.PI / 2, size * 0.75, 3);
        } else for (let i = 0; i < 4; i += 1) {  // Pipes
            const [px, tall] = [(i - 1.5) * 4, size * (0.6 + 0.6 * hash(x, i))];
            for (let dy = 0; dy < tall; dy += 1) { dot(tones[1], px, -dy, 4); dot(tones[0], px, -dy); dot(tones[2], px + 3, -dy); }
            dot(tones[0], px, -tall, 4); dot(tones[2], px + 1, -tall, 2);
        }
    }

    // Beams of light from the surface, in dots
    const paintRays = (stage, salt) => {
        const color = stage.rgb(stage.state.colors.ray), high = Math.round(stage.H * 1.15);
        return paint(stage, stage.W + 60, high, (x, y) => {
            const beam = noise((x + y * 0.42) / 13, salt) * 0.75 + noise((x + y * 0.42) / 5, salt + 1) * 0.25;
            return (beam - 0.5) * 2.4 * (1 - y / high) > stage.dither(x, y) ? color : null;
        });
    };

    // The sky with what floats in it, the sea behind the rock, and the water under it down to the dark
    function paintWorld(stage) {
        const {W, H, light, random, state} = stage, {colors, line, horizon, deep, extra} = state;
        const world = stage.canvas(W, state.dive + H + extra), pen = stage.context(world);
        const even = (list) => list.map((color, i) => [i / (list.length - 1), color]);
        pen.drawImage(stage.sky(even(colors.sky), horizon + extra), 0, 0);
        pen.drawImage(stage.sky(even(colors.sea), line - horizon + 4), 0, horizon + extra);
        pen.fillStyle = colors.water[colors.water.length - 1][1];
        pen.fillRect(0, line + extra, W, world.height);
        pen.drawImage(stage.sky(colors.water, deep), 0, line + extra);
        if (!light) for (let i = 0; i < W * 0.7; i += 1) {
            const [x, y] = [Math.floor(random() * W), Math.floor(random() ** 1.6 * horizon * 0.8)];
            stage.dot(x, y, i % 4 ? '#5fa5b0' : '#eafff4', 1, 1, pen);
        }
        const [sx, sy, sr] = [state.lamp.x, state.lamp.y + extra, state.lamp.r];
        for (const [far, share, strength] of [[3.2, 0.16, 1.1], [1.9, 0.36, 1.3]]) pen.drawImage(halo(stage, sr * far, stage.mix(colors.sky[2], colors.lamp, share), strength),
            Math.round(sx - sr * far), Math.round(sy - sr * far));
        pen.drawImage(paint(stage, sr * 2 + 1, sr * 2 + 1, (x, y) => {
            if (Math.hypot(x - sr, y - sr) > sr + 0.3) return null;
            const crater = !light && [[0.6, 0.7, 0.26], [1.3, 1.1, 0.33], [0.8, 1.45, 0.18], [1.35, 0.5, 0.14]].some(([a, b, r]) => Math.hypot(x - a * sr, y - b * sr) < r * sr);
            return stage.rgb(crater ? '#d5d9bd' : colors.lamp);
        }), sx - sr, sy - sr);
        // Two palms on a small island, far out
        const [ix, iy, size] = [Math.round(W * 0.17), horizon + extra, stage.clamp(Math.round(H / 9), 14, 26)];
        for (let dx = -size; dx <= size; dx += 1) {
            const up = Math.round(Math.cos((dx / size) * 1.57) ** 0.7 * size * 0.26);
            stage.dot(ix + dx, iy - up, colors.isle[1], 1, up + 1, pen); stage.dot(ix + dx, iy - 1, colors.isle[2], 1, 2, pen);
        }
        for (const [at, lean, tall] of [[-0.2, -0.32, 1], [0.22, 0.4, 0.72]]) {
            const bend = (k) => ix + size * (at + lean * k * k);
            for (let i = 0; i < size * tall; i += 1) stage.dot(bend(i / (size * tall)), iy - size * 0.2 - i, colors.isle[0], i < 3 ? 2 : 1, 1, pen);
            const [cx, cy] = [bend(1), iy - size * (0.2 + tall)];
            for (const [way, up] of [[-1, 0.5], [1, 0.5], [-1, 1.1], [1, 1.1], [-0.5, 1.6], [0.6, 1.6]]) for (let i = 0; i < size * 0.55; i += 0.5) {
                const k = i / (size * 0.55);
                stage.dot(cx + way * i, cy - Math.sin(k * 2.7) * size * 0.2 * up + k * k * size * 0.2, colors.isle[k > 0.5 ? 0 : 1], 1, k < 0.75 ? 2 : 1, pen);
            }
        }
        return world;
    }

    function paintCloud(stage, wide, salt) {
        const puffs = [[0.13, 0.265, 0.055], [0.26, 0.21, 0.1], [0.43, 0.15, 0.135], [0.6, 0.19, 0.11], [0.74, 0.225, 0.085], [0.88, 0.27, 0.05]]
            .map(([x, y, r]) => [wide * (salt % 2 ? x : 1 - x), wide * (y + 0.03 * hash(x * 9, salt)), wide * r]);
        const tones = stage.state.colors.cloud.map(stage.rgb), inside = (x, y) => y < wide * 0.31 && puffs.some(([a, b, r]) => Math.hypot(x - a, y - b) < r);
        const shade = (x, y) => Math.min(2, Math.floor(Math.max(0, y / wide / 0.32 - 0.35) * 2.6 + stage.dither(x, y) * 0.8));
        return paint(stage, wide, wide * 0.34, (x, y) => (inside(x, y) ? tones[!inside(x - 1, y - 2) ? 0 : shade(x, y)] : null));
    }

    function paintKelp(stage, long, [dark, middle, light], droops) {
        const leaf = (right, droop) => paint(stage, 12, 8, (x, y) => {
            const along = right ? x : 11 - x, bend = 5.5 - Math.sin((along / 12) * 2.2) * droop, thick = Math.sin(((along + 1) / 13) * Math.PI) * 1.9;
            return Math.abs(y - bend) <= thick ? stage.rgb(y < bend - 0.4 ? light : y > bend + 0.6 ? dark : middle) : null;
        });
        const target = stage.canvas(27, Math.ceil(long / BAND) * BAND + 8), pen = stage.context(target), high = target.height;
        for (let i = 0; i < long; i += 1) stage.dot(13, high - i - 1, dark, i < long * 0.8 ? 2 : 1, 1, pen);
        const leaves = [leaf(false, droops), leaf(true, droops)];
        for (let i = 8; i < long; i += 9) { const right = (i / 9) & 1; pen.drawImage(leaves[right], right ? 15 : 1, high - i - 7); }
        return target;
    }

    // ---------------- The whale ----------------
    // A drawn shape with a body: thick in the middle and thin at its edges, in the light of the two bubbles.
    // `skin` returns the colors of a cell and how much lighter it is. One picture for each step of the light.
    const STEPS = 6;
    function solid(stage, {width, height, left, top, round, draw, skin}) {
        const {H, state, clamp} = stage, inside = shape(stage, width, height, draw), thick = new Float32Array(width * height), at = (x, y) => y * width + x;
        const least = (x, y, ways) => ways.reduce((low, [dx, dy, far]) => Math.min(low, thick[at(x + dx, y + dy)] + far), 999);
        for (let y = 1; y < height - 1; y += 1) for (let x = 1; x < width - 1; x += 1) thick[at(x, y)] = inside(x, y) ? least(x, y, [[-1, 0, 1], [0, -1, 1], [-1, -1, 1.41], [1, -1, 1.41]]) : 0;
        for (let y = height - 2; y > 0; y -= 1) for (let x = width - 2; x > 0; x -= 1) if (inside(x, y)) thick[at(x, y)] = Math.min(thick[at(x, y)], least(x, y, [[1, 0, 1], [0, 1, 1], [1, 1, 1.41], [-1, 1, 1.41]]));
        for (let i = 0; i < thick.length; i += 1) thick[i] = round * Math.sqrt(1 - (1 - Math.min(1, thick[i] / round)) ** 2);
        const reach = Math.max(1, Math.round(round / 7));
        for (let pass = 0; pass < 2; pass += 1) for (const [step, count, across, lines] of [[1, width, width, height], [width, height, 1, width]]) for (let line = 0; line < lines; line += 1) {
            const from = line * across, before = Float32Array.from({length: count}, (_, i) => thick[from + i * step]);
            for (let i = 0; i < count; i += 1) { let sum = 0; for (let k = -reach; k <= reach; k += 1) sum += before[clamp(i + k, 0, count - 1)]; thick[from + i * step] = sum / (2 * reach + 1); }
        }
        const light = new Float32Array(width * height), colors = new Array(width * height), edge = new Uint8Array(width * height), ramps = new Map();
        for (let y = 1; y < height - 1; y += 1) for (let x = 1; x < width - 1; x += 1) if (inside(x, y)) {
            const n = at(x, y), [nx, ny] = [thick[n - 1] - thick[n + 1], thick[n - width] - thick[n + width]], [lx, ly, lz] = [state.meet.x - x - left, state.meet.y - y - top, H * 0.24];
            const far = Math.hypot(lx, ly, lz), [ramp, more = 0] = skin(x, y, inside);
            if (!ramp) continue;
            light[n] = ((0.42 + 0.58 * (nx * lx + ny * ly + 2 * lz) / Math.hypot(nx, ny, 2) / far) ** 1.5 * 1.34) / (1 + (far / (H * 0.95)) ** 2) + more;  // Some of it comes around.
            edge[n] = !inside(x, y - 1) ? 2 : !inside(x - 1, y) || !inside(x + 1, y) || !inside(x, y + 1) ? 1 : 0;
            if (!ramps.has(ramp)) ramps.set(ramp, ramp.map(stage.rgb));
            colors[n] = ramps.get(ramp);
        }
        return Array.from({length: STEPS}, (_, step) => paint(stage, width, height, (x, y) => {
            const n = at(x, y), share = (step + 1) / STEPS;
            if (!colors[n]) return null;
            const tone = light[n] * share ** 1.4 * 6 + (stage.dither(x, y) - 0.5) * 0.8;  // Its outline comes first out of the dark.
            return colors[n][Math.floor(clamp(edge[n] ? Math.max(tone + edge[n] * 0.8, edge[n] + share * 1.9) : tone, 0, 5))];
        }));
    }

    // It lies around the two like an arm: the head under them on the left, and the tail up behind them on the
    // right. Its shape is drawn in shares of the window, so that all of it is in the picture in any window.
    function paintWhale(stage) {
        const {W, H, state, clamp} = stage, tall = W < H, top = Math.floor(H * 0.1), [width, height] = [W + 6, Math.ceil(H * 0.96)];
        const unit = clamp(Math.min(H, W * 1.05), 80, 300) / 180, tail = {x: W * (tall ? 0.87 : 0.885), y: H * (tall ? 0.2 : 0.3)};
        const path = (pen, points) => { pen.scale(W, H); pen.translate(0, -top / H); pen.beginPath(); pen.moveTo(...points[0]); points.slice(1).forEach((one) => pen.bezierCurveTo(...one)); pen.closePath(); pen.fill(); };
        const half = Math.round(clamp(Math.min(W * 0.115, H * 0.17), 11, 44)), f = half / 20, [tx, ty, thin] = [tail.x / W, (tail.y - 5 * f) / H, (2.9 * f) / W];
        const blow = state.blow = {x: Math.round(state.touchX + state.two.r), y: 0}, back = (pen) => path(pen, [[0.035, 0.72], [0.025, 0.615, 0.11, 0.55, 0.26, 0.535], [0.4, 0.52, 0.52, 0.525, 0.63, 0.545], [0.76, 0.57, tx - 0.055, 0.56, tx - thin, ty],
            [tx - thin, ty, tx + thin, ty, tx + thin, ty], [tx + 0.035, 0.6, 0.87, 0.75, 0.72, 0.86], [0.58, 0.965, 0.42, 1.01, 0.28, 0.99], [0.12, 0.965, 0.045, 0.87, 0.035, 0.72]]);
        // Under this line, from the mouth to the tail, it is pale and has furrows.
        const pale = shape(stage, width, height, (pen) => path(pen, [[-0.1, 0.775], [0.06, 0.79, 0.12, 0.845, 0.235, 0.812], [0.27, 0.802, 0.3, 0.85, 0.36, 0.875], [0.56, 0.93, 0.78, 0.8, 0.9, 0.5], [1, 0.5, 1.1, 1.2, 1.1, 1.2], [0.5, 1.2, 0, 1.2, -0.1, 1.2]]));
        const inside = shape(stage, width, height, back), first = (x, test) => { for (let y = 0; y < height; y += 1) if (test(x, y)) return y; return height; };
        const crown = Array.from({length: width}, (_, x) => { for (let y = Math.floor(H * 0.4); y < height; y += 1) if (inside(x, y)) return y + top; return Math.round(H * 0.54) + top; });
        const lines = Array.from({length: width}, (_, x) => { const from = first(x, (a, b) => pale(a, b) && inside(a, b)); let to = height - 1; while (to > from && !inside(x, to)) to -= 1; return [from, to]; });
        const eye = state.eye = {x: Math.round(W * (tall ? 0.31 : 0.3)), y: Math.round(H * 0.705), r: Math.round(12.5 * unit)};
        blow.y = crown[blow.x] - Math.round(3 * unit);
        // Its blowhole stands out a little, right under the partner's bubble.
        const draw = (pen) => { back(pen); pen.setTransform(1, 0, 0, 1, 0, 0); pen.beginPath(); pen.ellipse(blow.x + 0.5, crown[blow.x] - top + 2 * unit, 11 * unit, 5 * unit, 0, 0, 7); pen.fill(); };
        state.crown = crown;
        const spots = [[0.12, 0.625, 5], [0.195, 0.585, 6.5], [0.4, 0.6, 4], [0.47, 0.625, 6], [0.69, 0.66, 5], [0.76, 0.655, 3.5]];
        const body = solid(stage, {width, height, left: 0, top, round: Math.round(H * 0.2), draw, skin(x, row) {
            const y = row + top, [from, to] = lines[x], around = Math.hypot(x - eye.x, (y - eye.y) * 1.1) / eye.r;
            if (pale(x, row)) {
                const deep = (at) => Math.floor(((at - from) / Math.max(6, to - from)) * 7);
                if (row - from < 2) return [BELLY, x < W * 0.255 ? -0.7 : -0.05];
                return [BELLY, deep(row) !== deep(row - 1) ? -0.12 : 0.34];
            }
            if (pale(x, row + 2) && x < W * 0.22) return [SKIN, 0.2];  // The lip
            if (y < blow.y + 2.6 * unit && Math.abs(x - blow.x) < 5 * unit) return [SKIN, -1.2];
            if (Math.abs(x - blow.x) < 11 * unit && Math.abs(y - blow.y - 6 * unit) < 0.8) return [SKIN, -0.16];
            if (around > 1.42 && around < 2.5 && Math.abs(Math.sin((around - 1.42) * 5.4)) < 0.22 && Math.abs(x - eye.x) > eye.r * (y > eye.y ? 0.2 : 0)) return [SKIN, -0.16];  // Folds
            return [SKIN, spots.some(([a, b, r]) => Math.hypot(x - a * W, (y - b * H) * 1.5) < r * unit) ? 0.3 : 0];
        }});
        // The fluke at the end of the tail, seen from behind, and the fin at its side
        const fluke = solid(stage, {width: half * 2 + 4, height: Math.ceil(27 * f), left: tail.x - half, top: tail.y - 22 * f, round: Math.round(5 * f), skin: (x, y) => [(y / f - 18) / 9 > stage.dither(x, y) ? null : SKIN, Math.abs(x - half - 2) < 1 && y < 15 * f ? -0.1 : 0.12], draw(pen) {  // It melts into the tail.
            pen.translate(2, 2); pen.scale(f, f); pen.beginPath(); pen.moveTo(17, 40); pen.bezierCurveTo(17.6, 22, 17, 14, 10, 11); pen.bezierCurveTo(5, 9, 1, 5, 0, 0); pen.bezierCurveTo(5, 3.5, 14, 2, 20, 7);
            pen.bezierCurveTo(26, 2, 35, 3.5, 40, 0); pen.bezierCurveTo(39, 5, 35, 9, 30, 11); pen.bezierCurveTo(23, 14, 22.4, 22, 23, 40); pen.fill();
        }});
        const s = Math.min(W * 0.21, H * 0.27), root = {x: Math.round(W * 0.47), y: Math.round(H * 0.8)};
        const fin = solid(stage, {width: Math.ceil(s * 1.1) + 4, height: Math.ceil(s * 0.86) + 4, left: root.x, top: root.y, round: Math.round(s * 0.13), skin: (x, y, within) => [SKIN, within(x, y + 2) ? 0.1 : -0.12], draw(pen) {
            pen.translate(2, 2); pen.scale(s, s); pen.beginPath(); pen.moveTo(0, 0.1); pen.bezierCurveTo(0.06, 0.42, 0.42, 0.8, 1.05, 0.8); pen.bezierCurveTo(1, 0.52, 0.72, 0.16, 0.4, 0.02); pen.bezierCurveTo(0.25, -0.02, 0.1, 0, 0, 0.1); pen.fill();
        }});
        const under = shape(stage, fin[0].width, fin[0].height, (pen) => pen.drawImage(fin[0], 0, 0));
        const shade = paint(stage, fin[0].width + 3, fin[0].height + 3, (x, y) => (under(x - 1, y - 2) || under(x + 1, y - 2) || under(x, y + 1) ? stage.rgb(SKIN[0]) : null));
        return {body, fluke, fin, shade, top, tail, half, f, root};
    }

    // Where the whale has gone at a time: it comes up a little to take the one on its brow, and swims off to the left.
    function whaleAt({W, H, ease, span}, t) {
        const go = span(t, GO, GO + 1700), near = ease.inOut(span(t, SETTLE - 120, SETTLE + 180)), puff = Math.sin(span(t, PUFF - 60, PUFF + 360) * Math.PI);
        return {x: -W * 0.72 * go ** 1.5, y: Math.sin(t * 0.0021) * 1.4 - near * H * 0.022 + puff * H * 0.02 + H * 0.12 * go ** 2 + (1 - ease.out(span(t, TOUCH, WAKE + 500))) * H * 0.03, go};
    }

    // A picture whose cells `bend` moves up and down, a strip of two at a time
    function drawBent(g, image, x, y, bend) {
        for (let at = 0; at < image.width; at += 2) g.drawImage(image, at, 0, 2, image.height, x + at, Math.round(y + bend(at)), 2, image.height);
    }

    function drawWhale(stage, t, down, glow) {
        const {W, H, g, state, ease, span, lerp} = stage, {whale, eye} = state, {x, y, go} = whaleAt(stage, t), [left, up] = [Math.round(x), y + down];
        const step = Math.min(STEPS - 1, Math.floor(glow * STEPS)), {body, fluke, fin, shade, top, tail, half, f, root} = whale, middle = Math.round(W * 0.5);
        if (up + top > H) return;
        // One slow beat of the tail as it sets off, and a small one before
        const beat = t < GO - 260 ? Math.sin(t * 0.0026) * H * 0.012 : -Math.sin(span(t, GO - 260, GO + 160) * Math.PI) * H * 0.05 + Math.sin(span(t, GO + 160, GO + 1100) * Math.PI) * H * 0.14;
        const sweep = (at) => beat * Math.max(0, at / W - 0.5) ** 2 * 6;
        g.globalAlpha = Math.min(1, Math.ceil(glow * 24) / 5);
        g.drawImage(body[step], 0, 0, middle, body[step].height, left, Math.round(up + top), middle, body[step].height);
        for (let at = middle; at < body[step].width; at += 2) g.drawImage(body[step], at, 0, 2, body[step].height, left + at, Math.round(up + top + sweep(at)), 2, body[step].height);
        drawBent(g, fluke[step], Math.round(left + tail.x - half - 2), up + tail.y - 23 * f + sweep(tail.x), (at) => -beat * 0.35 * (Math.abs(at - half - 2) / half) ** 1.6);
        const row = (go > 0 ? Math.sin(span(t, GO - 100, GO + 900) * Math.PI) * -0.24 : 0) + Math.sin(t * 0.0024) * 0.05, stroke = (at) => row * at ** 1.4 * 0.45;
        drawBent(g, shade, left + root.x, up + root.y, stroke);
        drawBent(g, fin[step], left + root.x, up + root.y, stroke);
        g.globalAlpha = Math.min(1, Math.round(glow * 10) / 6);
        // A heavy lid: it opens in two pulls, and shuts for a moment when the whale takes the one on its brow.
        const open = ease.inOut(span(t, WAKE, WAKE + 200)) * 0.36 + ease.inOut(span(t, WAKE + 260, WAKE + 480)) * 0.64, blink = Math.sin(span(t, SETTLE - 60, SETTLE + 260) * Math.PI);
        drawEye(stage, eye.x + left, Math.round(eye.y + up), open * (1 - blink ** 0.6), ease.inOut(span(t, SETTLE - 260, SETTLE)),
            lerp(lerp(-0.1, 0.75, ease.inOut(span(t, WAKE + 500, WAKE + 660))), -0.05, ease.inOut(span(t, SETTLE, SETTLE + 200))), -0.8);
        g.globalAlpha = 1;
    }

    // Its eye, dark and wet, with the two in it. `open` goes from 0 to 1, `smile` lifts the lower lid.
    function drawEye(stage, x, y, open, smile, lookX, lookY) {
        const {eye: {r}, eyeCanvas: canvas, eyeTones: tones} = stage.state, pen = canvas.getContext('2d'), picture = pen.createImageData(canvas.width, canvas.height);
        const [mx, my, wide] = [canvas.width / 2, canvas.height / 2, r * 1.28], [bx, by] = [lookX * r * 0.24, lookY * r * 0.14 + r * 0.05];
        for (let row = 0, n = 0; row < canvas.height; row += 1) for (let col = 0; col < canvas.width; col += 1, n += 4) {
            const [px, py] = [col - mx + 0.5, row - my + 0.5], u = px / wide, round = 1 - u * u;
            if (round <= 0) continue;
            const shut = r * 0.36 * round ** 0.72, low = stage.lerp(shut, r * (0.86 - smile * 0.24) * round ** 0.72, Math.sqrt(open)), upper = stage.lerp(shut - 0.5, -r * 0.62 * round ** 0.62 + u * r * 0.1, open), brow = -r * 1.16 * round ** 0.6;
            let tone = null;
            if (py > upper && py < low) {
                const [dx, dy] = [px - bx, py - by], far = Math.hypot(dx, dy) / r;
                const lit = [[-0.34, -0.2, 0.24, tones.mine], [0.2, -0.26, 0.17, tones.theirs]].map(([a, b, size, color]) => {
                    const f = Math.hypot(dx / r - a, dy / r - b) / size;
                    return f < 0.62 ? tones.white : f < 1 ? color : null;
                }).find(Boolean);
                if (lit) tone = lit;
                else if (far < 1) tone = far < 0.52 ? tones.iris[0] : tones.iris[Math.floor(stage.clamp((dy / r) * 3.4 + 1.2 + (far > 0.9 ? -1.4 : 0) + stage.dither(col, row) * 0.8, 0, 4))];
                else tone = tones.pale[far > 1.16 || py < upper + 2 ? 1 : 0];
                if (py < upper + 1.4) tone = tones.iris[0];
            } else if (py >= low && py < low + 1.6) tone = tones.lid[open < 0.1 ? 0 : 4];
            else if (py >= low && py < r * 0.9 * round ** 0.72) tone = tones.lid[(py - low) / r > stage.dither(col, row) ? 2 : 3];
            else if (py <= upper && py > brow) tone = py > upper - 1.2 ? tones.lid[open < 0.1 ? 0 : 1] : py > upper - 2.6 ? tones.lid[5] : tones.lid[Math.floor(stage.clamp(4.1 + u * 0.5 - Math.abs((py - brow) / Math.max(2, upper - brow) - 0.42) * 1.9 + (stage.dither(col, row) - 0.5) * 0.9, 1, 5))];
            else if (py <= brow && py > brow - 1.3) tone = tones.lid[2];
            if (tone) { [picture.data[n], picture.data[n + 1], picture.data[n + 2]] = tone; picture.data[n + 3] = 255; }
        }
        pen.putImageData(picture, 0, 0);
        stage.g.drawImage(canvas, Math.round(x - mx), Math.round(y - my));
    }

    // Far out at the end, it has come up to breathe, and the one that left sits on its back.
    function paintFarWhale(stage) {
        const wide = Math.round(stage.clamp(stage.W * 0.22, 34, 88)), unit = wide / 70, high = Math.ceil(24 * unit), [dark, body, rim] = stage.state.colors.far.map(stage.rgb);
        const inside = shape(stage, wide, high, (pen) => {
            pen.scale(unit, unit); pen.beginPath(); pen.moveTo(15, 24); pen.bezierCurveTo(24, 20, 30, 12, 43, 10.5); pen.bezierCurveTo(58, 9, 68, 12, 69.5, 24); pen.fill();
            pen.beginPath(); pen.moveTo(7, 24); pen.bezierCurveTo(8.5, 18, 8, 14.5, 5, 12); pen.bezierCurveTo(2, 9.5, 0.3, 6, 0, 2.5); pen.bezierCurveTo(4, 5, 7.5, 5.5, 10, 9); pen.bezierCurveTo(12.5, 5, 17, 5, 21, 2);
            pen.bezierCurveTo(20.5, 6, 18.5, 10, 15, 12); pen.bezierCurveTo(12.5, 14, 12, 18, 12.5, 24); pen.fill();
        });
        return paint(stage, wide, high, (x, y) => {
            if (!inside(x, y)) return null;
            if (!inside(x, y - 1)) return rim;
            const [u, v] = [x / unit, y / unit];
            if (Math.hypot(u - 60, v - 17.5) < 1.1) return stage.rgb('#04101f');
            if (u > 52 && v > 21 + (69 - u) * 0.05) return stage.rgb(stage.mix(stage.state.colors.far[1], 'white', 0.45));  // Its pale chin
            return (v / 24 - 0.5) * 1.7 > stage.dither(x, y) ? dark : body;
        });
    }

    // `clock` runs on from the show into the rest.
    function farWhale(stage, cam, clock) {
        const {g, state, span, ease, mine} = stage, {farWhale: image, farAt, colors} = state, up = ease.inOut(span(clock, BREAK + 260, BREAK + 860));
        if (up <= 0) return;
        const seen = Math.round(image.height * up + Math.sin(clock * 0.0013) * 1.2 * up - 1), [x, y] = [farAt.x, farAt.y - cam], unit = image.width / 70, [px, py] = [x + 38 * unit, y - seen + 11.4 * unit];
        if (seen < 2) return;
        stage.fine.save();  // What is still under water can't be seen.
        stage.fine.beginPath(); stage.fine.rect(0, 0, stage.w, y * (stage.cell / 2) - 2); stage.fine.clip();
        stage.pokemon(mine, px, Math.round(py) + 1, {scale: farAt.scale});
        stage.fine.restore();
        g.drawImage(image, 0, 0, image.width, Math.min(seen, image.height), x, y - seen, image.width, Math.min(seen, image.height));
        const ring = Math.round(Math.sin(clock * 0.002) * 1.5);
        for (const [from, to, row, color] of [[0.08, 1.04, 0, colors.foam], [-0.05, 0.12, 1, colors.shine], [0.5, 1.16, 2, colors.shine]]) stage.dot(x + image.width * from - ring, y + row - 1, color, Math.round(image.width * (to - from)) + ring * 2, 1);
        // Its breath: a small fountain, that rises, opens and falls back
        const beat = (clock - BREAK - 700 + 5200) % 5200, [bx, by] = [x + 54 * unit, y - seen + 10 * unit];
        if (clock > BREAK + 700 && beat < 1900) for (let i = 0; i < 40; i += 1) {
            const k = span(beat, i * 24, i * 24 + 820);
            if (k <= 0 || k >= 1) continue;
            const side = (i % 2 ? 1 : -1) * (0.55 + hash(i, 33) * 0.45), size = k < 0.45 && i % 4 === 0 ? 2 : 1;
            stage.dot(bx + side * k ** 1.3 * 9 * unit, by - 15 * unit * 4 * k * (1 - k) * (0.8 + 0.2 * hash(i, 34)), stage.light ? colors.spray[i % 3 ? 1 : 0] : i % 3 ? colors.foam : colors.shine, size, size);
        }
    }

    // ---------------- What moves ----------------
    // The water line in front, the light under it, and what glitters behind it
    function surface(stage, cam, clock) {
        const {W, g, state} = stage, {colors, line, horizon} = state, y = line - cam;
        if (y < -12) return;
        for (const {x, row, long, beat} of state.glitter) {
            const on = Math.sin(clock * 0.0021 + beat);
            if (on > 0.1) stage.dot(x - (on > 0.6 ? 1 : 0), horizon + row - cam, colors.shine, on > 0.6 ? long + 2 : long, 1);
        }
        const shallow = colors.water[0][1];
        for (let x = 0; x < W; x += 1) {
            const up = state.swell(x, clock);
            g.fillStyle = shallow; g.fillRect(x, y - up, 1, up + 3);
            g.fillStyle = colors.foam; g.fillRect(x, y - up, 1, up !== state.swell(x + 1, clock) ? 2 : 1);
            if ((x + Math.floor(clock / 240)) % 11 < 5) g.fillRect(x, y - up + 3, 1, 1);
        }
        for (let i = -1; i <= 1; i += 2) for (let k = 0; k < 9; k += 1) {  // Foam where it meets the rock
            const far = state.stand + 3 + k * 1.6 + Math.sin(clock * 0.002 + i) * 2;
            if (hash(k, i) > 0.3) stage.dot(stage.home.x + i * far, y - 2 - (k % 2), colors.foam, k < 4 ? 3 : 2, k < 3 ? 2 : 1);
        }
    }

    // A tall plant that sways, from its foot at x, y up. The picture of it is cut into bands of 4 cells that
    // move on their own, which costs far less than to draw every leaf.
    const BAND = 4;
    function kelp(stage, g, {x, long, beat, images}, y, clock) {
        const image = images[Math.floor(clock / 420 + beat) & 1], middle = image.width >> 1, [foot, left] = [Math.round(y), Math.round(x) - middle];
        for (let i = 0; i <= image.height - BAND; i += BAND) {
            const row = foot - i - BAND;
            if (row > stage.H || row < -BAND) continue;
            const bend = Math.sin(i * 0.045 - clock * 0.0017 + beat) * (2 + (i / long) * 9);
            g.drawImage(image, 0, image.height - i - BAND, image.width, BAND, left + Math.round(bend), row, image.width, BAND);
        }
    }

    // The air of a bubble is behind the Pokémon in it, its skin in front. `flat` is where another one presses.
    function bubble(stage, {x, y, r, wide = 1, high = 1, beat = 0, flat = null, side = 1}, color) {
        const {g, front} = stage, rows = [], tall = r * high;
        for (let j = -Math.round(tall); j <= Math.round(tall); j += 1) {
            const half = r * wide * Math.sqrt(Math.max(0, 1 - (j / (tall + 0.4)) ** 2)), wave = Math.sin(j * 0.17 + beat) * Math.min(0.9, r * 0.03);
            let [left, right] = [Math.round(x - half - wave), Math.round(x + half - wave)];
            if (flat !== null) { if (side > 0) right = Math.min(right, flat); else left = Math.max(left, flat); }
            if (right >= left) rows.push([Math.round(y + j), left, right, j / tall]);
        }
        g.globalAlpha = 0.16; g.fillStyle = '#d9fbff';
        for (const [row, left, right] of rows) g.fillRect(left, row, right - left + 1, 1);
        g.globalAlpha = 1;
        rows.forEach(([row, left, right, k], i) => {
            const [above, below] = [rows[i - 1] || [0, x, x], rows[i + 1] || [0, x, x]];
            const [inL, inR] = [Math.max(left, Math.max(above[1], below[1]) - 1), Math.min(right, Math.min(above[2], below[2]) + 1)];
            front.fillStyle = k < 0.25 ? '#ffffff' : '#a9eaf4'; front.fillRect(left, row, inL - left + 1, 1);
            front.fillStyle = k < -0.45 ? '#ffffff' : k < 0.1 ? '#c4f3f8' : color; front.fillRect(inR, row, right - inR + 1, 1);
            if (k > 0.05) for (let n = 1; n < r * 0.16 * k + 1; n += 1) if (stage.dither(inR - n, row) < 0.62 - n * 0.08) stage.dot(inR - n, row, color, 1, 1, front);
            if (flat !== null && (side > 0 ? right === flat : left === flat)) stage.dot(flat, row, '#ffffff', 1, 1, front);
        });
        for (let a = 0; a < 1; a += 0.5 / r) {  // Where light falls in, and a little of it at the other side
            const angle = Math.PI * (1.08 + a * 0.3), low = Math.PI * (0.14 + a * 0.16);
            stage.dot(x + Math.cos(angle) * r * wide * 0.87, y + Math.sin(angle) * tall * 0.87, '#ffffff', r > 16 ? 2 : 1, r > 16 ? 2 : 1, front);
            stage.dot(x + Math.cos(low) * r * wide * 0.87, y + Math.sin(low) * tall * 0.87, '#e6fdff', 1, 1, front);
        }
        const spot = Math.PI * 1.46;
        stage.dot(x + Math.cos(spot) * r * wide * 0.87, y + Math.sin(spot) * tall * 0.87, '#ffffff', r > 16 ? 3 : 2, r > 16 ? 2 : 1, front);
    }

    // A small bubble, from one cell to a ring
    function pearl(stage, x, y, size, g) {
        if (size < 2) stage.dot(x, y, '#dffcff', 1, 1, g);
        else if (size < 3) stage.dot(x, y, '#dffcff', 2, 2, g);
        else for (let dy = 0; dy < size; dy += 1) for (let dx = 0; dx < size; dx += 1) {
            const far = Math.hypot(dx - (size - 1) / 2, dy - (size - 1) / 2);
            if (far < size / 2 + 0.1 && far > size / 2 - 1.1) stage.dot(x + dx, y + dy, dx + dy < size ? '#ffffff' : '#8fdcec', 1, 1, g);
            else if (dx === 1 && dy === 1 && size > 4) stage.dot(x + dx, y + dy, '#ffffff', 1, 1, g);
        }
    }

    function fish(stage, x, y, right, kind, clock) {
        const image = stage.state.fish[kind][Math.floor(clock / 130) & 1], {g} = stage;
        if (!right) g.drawImage(image, Math.round(x - 4), Math.round(y - 2));
        else { g.save(); g.translate(Math.round(x + 5), Math.round(y - 2)); g.scale(-1, 1); g.drawImage(image, 0, 0); g.restore(); }
    }

    // A small cloud of foam, light above and with a shade below
    function puff(stage, x, y, r) {
        for (let dy = -Math.ceil(r); dy <= r; dy += 1) {
            const half = Math.sqrt(Math.max(0, r * r - dy * dy));
            if (half >= 0.5) stage.dot(x - half, y + dy, dy > r * 0.45 ? '#7fd3df' : dy > r * 0.05 ? '#c4f3f4' : '#f4ffff', Math.round(half * 2), 1);
        }
    }

    const shadow = (stage, x, wide, cam) => {
        const half = Math.round(Math.min(wide / 2, stage.state.stand - 2));
        if (half <= stage.state.stand * 0.2) return;
        stage.dot(x - half, stage.home.y - 1 - cam, stage.state.shade, half * 2, 1);
        stage.dot(x - half * 0.8, stage.home.y - cam, stage.state.shade, Math.round(half * 1.6), 1);
    };

    // A jellyfish: a bell with folds and a frill, thick arms under it, and threads that trail behind
    function paintJelly(stage, size, color) {
        const tones = [stage.mix(color, 'white', 0.78), stage.mix(color, 'white', 0.4), color, stage.mix(color, '#062238', 0.42), stage.mix(color, '#062238', 0.7)], rgbs = tones.map(stage.rgb);
        const bells = [0, 1, 2, 3, 4, 5, 6, 7].map((frame) => {
            const pulse = Math.sin((frame / 8) * Math.PI * 2), wide = size * (1 + pulse * 0.13), high = size * (1 - pulse * 0.1), mid = Math.ceil(size * 1.2);
            return paint(stage, mid * 2 + 1, Math.ceil(size * 1.65), (x, row) => {
                const [dx, dy] = [x - mid, row - Math.ceil(size * 1.12)], half = dy < 0 ? wide * Math.max(0, 1 - Math.abs(dy / high) ** 2.3) ** 0.5 : wide * (1 - (dy / size) * (0.5 - pulse * 0.45)), k = dx / half;
                if (half < 1.5 || Math.abs(dx) > half || dy > size * (0.17 + 0.13 * Math.abs(Math.cos(Math.asin(k) * 3.5)))) return null;
                if (dy >= 0) return rgbs[Math.abs(Math.cos(Math.asin(k) * 3.5)) < 0.3 ? 3 : dy < size * 0.08 ? 1 : k < 0.2 ? 2 : 3];
                const edge = Math.abs(dx) > half - 1.2 || -dy > high * Math.max(0, 1 - Math.abs(dx / wide) ** 2) ** 0.43 - 1.2;
                if (edge) return rgbs[k < 0.35 ? 0 : 2];
                const shine = Math.hypot(k + 0.42, dy / high + 0.62) < 0.2, heart = Math.hypot(dx / size, dy / high + 0.34), fold = Math.abs(Math.sin(Math.asin(k) * 3.5)) < 0.14 && dy > -high * 0.62;
                const dark = 1.3 + k * 1.5 + (dy / high + 0.5) * 1.1 + (fold ? 0.8 : 0) - (heart < 0.3 && heart > 0.17 ? 1.3 : 0);
                return rgbs[shine ? 0 : Math.floor(stage.clamp(dark + stage.dither(x, row) * 0.8, 1, 4))];
            });
        });
        return {size, tones, bells, glow: halo(stage, size * 2.9, stage.mix(color, '#0a3350', 0.45), 0.5)};
    }
    function jelly(stage, {look: {size, tones, bells, glow}, beat}, x, y, clock) {
        if (y < -size * 6 || y > stage.H + size * 2) return;
        const {g} = stage, phase = clock * 0.0034 + beat, bell = bells[((Math.floor((phase / (Math.PI * 2)) * 8) % 8) + 8) % 8];
        g.drawImage(glow, Math.round(x - glow.width / 2), Math.round(y - glow.height / 2 - size * 0.2));
        for (let i = 0; i < 7; i += 1) for (let k = 0; k < size * (3.4 - Math.abs(i - 3) * 0.32); k += 1) {
            const fine = k / size;
            stage.dot(x + (i - 3) * size * 0.27 * (1 - fine * 0.1) + Math.sin(fine * 2.6 - phase * 1.2 + i * 0.5) * size * 0.1 * fine, y + size * 0.14 + k, tones[fine < 1.2 ? 2 : fine < 2.2 ? 3 : 4], 1, 1);
        }
        for (const side of [-0.38, 0.3, -0.04]) for (let k = 0; k < size * (side < 0 ? 1.9 : 1.6); k += 1) {
            const fine = k / size, thick = Math.max(1, Math.round(size * 0.24 * (1 - fine / 2) + Math.sin(k * 0.9 + side * 9) * 0.8));
            const px = x + side * size + Math.sin(fine * 2.6 - phase * 1.2 + side) * size * 0.14 * fine - thick / 2;
            stage.dot(px, y + size * 0.12 + k, tones[2], thick, 1); stage.dot(px, y + size * 0.12 + k, tones[k & 2 ? 1 : 0], 1, 1); if (thick > 2) stage.dot(px + thick - 1, y + size * 0.12 + k, tones[3], 1, 1);
        }
        g.drawImage(bell, Math.round(x - (bell.width - 1) / 2), Math.round(y - Math.ceil(size * 1.12)));
    }

    // Water thrown up at x: thick jets that rise, bend outward and fall back into the sea. They are round
    // masses that melt into each other, so that all of it is one shape. `behind` is the far side, which is darker.
    function crown(stage, x, y, part, wide, tall, behind) {
        if (part <= 0 || part >= 1) return;
        const {state: {colors, sprayCanvas: canvas}} = stage, pen = canvas.getContext('2d'), middle = canvas.width >> 1, foot = 3, line = canvas.height - foot, masses = [];
        const [count, thin] = [behind ? 5 : 8, Math.min(1, 1.25 * (1 - part)) ** 0.8];
        for (let i = 0; i < count; i += 1) {
            const way = ((i + 0.5) / count) * 2 - 1 + (hash(i, behind ? 93 : 92) - 0.5) * 0.2, high = (1 - Math.abs(way) ** 1.5 * 0.6) * (0.5 + 0.55 * hash(i, behind ? 91 : 98)), long = Math.sqrt(high);
            for (let j = 0; j < 15; j += 1) {
                const own = hash(i * 13 + j, behind ? 95 : 96) - 0.5, k = (part * 1.45 - j * 0.037) / long / (1 + own * 0.3);  // How far along its way this mass is
                if (k <= 0 || k >= 1) continue;
                // It leaves in one piece with the others, and they part on their way down.
                // The last ones rise less, so that its foot stays full while the top comes down.
                masses.push([middle + way * wide * (0.62 + 0.85 * k) + own * wide * 0.7 * k * k, line - tall * high * (1 + own * 0.3) * (1 - 0.72 * (j / 14) ** 1.3) * 4 * k * (1 - k), Math.max(0.6, wide * 0.29 * (0.1 + 0.9 * (j / 14) ** 0.7) * thin * (1 + own * 0.5 * k)), j < 2]);
            }
        }
        const swell = Math.sin(Math.PI * part ** 0.55);
        for (let i = 0; i < 13; i += 1) masses.push([middle + (i / 6 - 1) * wide * (0.8 + 0.5 * part), line + 1, wide * (0.1 + 0.14 * hash(i, 94)) * swell + 0.4, false]);
        pen.clearRect(0, 0, canvas.width, canvas.height);
        const round = (cx, cy, r) => { for (let dy = -Math.floor(r); dy <= r; dy += 1) { const half = Math.sqrt(r * r - dy * dy), row = Math.round(cy + dy); if (row < line + foot * (1 - Math.abs(cx - middle) / wide / 1.4)) pen.fillRect(Math.round(cx - half), row, Math.max(1, Math.round(half * 2)), 1); } };
        const tones = [...colors.spray, colors.foam], passes = [[0, 0.3, 0.4, 1, 0.9], [1, 0, 0, 1, 0], [2, -0.16, -0.2, 0.78, 0], [3, -0.24, -0.34, 0.46, 0]];
        for (const [tone, dx, dy, size, more] of behind ? passes.slice(0, 3) : passes) {
            for (const [cx, cy, r, tip] of masses) if (tone || r > 2.4) { pen.fillStyle = tones[tip && tone === 2 && !behind ? 3 : tone]; round(cx + dx * r, cy + dy * r, r * size + more); }
        }
        (behind ? stage.g : stage.front).drawImage(canvas, Math.round(x) - middle, Math.round(y) - line + 1);
    }

    // Drops that are thrown up, fall, and make a small ring on the water or burst on the stone. Where each of
    // them comes down is known from the start, so that a picture only depends on its time.
    function throwDrops(stage, x, count, fast, wide) {
        const {H, state, home} = stage, pull = H * 0.0054;
        return Array.from({length: count}, (_, i) => {
            const drop = {x: x + (hash(i, 1) - 0.5) * wide, vx: (hash(i, 2) - 0.5) * fast * 0.75, vy: -fast * (0.45 + 0.6 * hash(i, 5)), size: i % 4 ? 1 : 2, pull, falls: 1};
            const ground = (at) => { const off = Math.abs(drop.x + drop.vx * at - home.x); return off < state.stand + 6 ? state.top + Math.max(0, off - state.stand * 0.72) * 0.8 : state.line; };
            const high = (at) => state.line - 3 + drop.vy * at + (pull * at * at) / 2;
            while (drop.falls < 90 && !(drop.vy + pull * drop.falls > 0 && high(drop.falls) >= ground(drop.falls) - 1)) drop.falls += 0.5;
            return Object.assign(drop, {high, ground: ground(drop.falls) - 1});
        });
    }
    function rain(stage, drops, since, cam) {
        const {front, state: {colors, line}} = stage, at = since / 41.7;
        if (at > 0) for (const drop of drops) {
            const after = at - drop.falls, [x, y] = [drop.x + drop.vx * Math.min(at, drop.falls), drop.high(at) - cam];
            if (after < 0) stage.dot(x, y, drop.size > 1 ? colors.foam : colors.shine, drop.size, Math.abs(drop.vy + drop.pull * at) > 2.4 ? drop.size + 1 : drop.size, front);
            else if (after < 6) {
                const onStone = drop.ground < line - 2, wide = Math.round(onStone ? Math.min(2, after) : 1 + after);
                for (const side of [-wide, wide]) stage.dot(x + side, drop.ground - (onStone && after > 2 ? 1 : 0) - cam, colors.foam, onStone ? 1 : 2, 1, front);
            }
        }
    }

    // Everything but the two and the whale, seen from `cam` cells below the start
    function scenery(stage, cam, clock, at = null, faster = 0) {
        const {W, H, g, front, state, span} = stage, {colors, line, extra} = state, dark = span(cam, state.dive * 0.5, state.dive * 0.97);
        g.drawImage(state.world, 0, -extra - cam);
        if (cam < H) state.clouds.forEach(({image, x, y, pace}) => g.drawImage(image, Math.round(((x + clock * pace) % (W + image.width)) - image.width), Math.round(y - cam)));
        g.globalAlpha = 0.28;
        g.drawImage(state.far, 0, Math.round(line - cam * 0.62));
        g.globalAlpha = 1;
        const bright = 0.5 * (1 - cam / (state.dive * 0.8));
        if (bright > 0) {
            g.globalAlpha = bright;
            state.rays.forEach((image, i) => g.drawImage(image, Math.round(-30 + Math.sin(clock * 0.0006 + i * 2) * 26), Math.round(line + 2 - cam * 0.92)));
            g.globalAlpha = 1;
        }
        surface(stage, cam, clock);
        g.drawImage(state.reef, 0, state.reefTop - cam);
        for (const one of state.kelps) kelp(stage, g, one, line + one.depth - cam, clock);
        for (const {x, y, pace, beat} of state.idle) {
            const px = ((x + clock * pace) % (W + 20) + W + 20) % (W + 20) - 10, row = line + y - cam + Math.sin(clock * 0.0015 + beat) * 1.5;
            if (row > line - cam + 4 && row < H + 4) fish(stage, px, row, pace > 0, 0, clock);
        }
        for (const {x, y, beat} of state.school) {  // They make way for the bubble, and close behind it.
            let [px, py] = [x - (clock - 1500) * 0.006, line + y - cam + Math.sin(clock * 0.004 + beat)];
            const [dx, dy] = at ? [px - at.x, py - at.y] : [999, 0], far = Math.hypot(dx, dy) || 1, room = (at?.r || 0) + 9, reach = room * 1.9;
            if (far < reach) { const away = (room + (far / reach) * (reach - room) - far) * (at.push ?? 1); px += (dx / far) * away; py += (dy / far) * away; }
            if (py > line - cam + 4 && py < H + 6) fish(stage, px, py, dx > 0 && far < reach, 1, clock + beat * 100);
        }
        if (dark > 0) {  // The light stays behind, and with it everything that it fell on.
            g.globalAlpha = dark;
            g.drawImage(state.dark, 0, 0);
            g.globalAlpha = 1;
        }
        for (const one of state.snow) {  // Small things that float in the water
            const y = ((one.y - cam * one.near + clock * 0.002) % H + H) % H;
            if (y > line - cam + 6) stage.dot(one.x + Math.sin(clock * 0.0007 + one.beat) * 3, y, dark > 0.6 ? '#3f86a8' : colors.ray, 1, 1 + Math.min(3, Math.floor(faster * one.near * 0.25)));
        }
        if (dark < 1) for (const one of state.closeKelps) kelp(stage, front, one, line + one.depth - cam * 1.45, clock);
    }

    TradeShow.add('deep-sea', {
        title: 'Through the deep',
        cell: 4,
        length: 6500,
        rate: 60,

        async load(stage) {
            const {W, H, home, light, mine, theirs, random, state, clamp} = stage;
            const colors = state.colors = light ? DAY : NIGHT, line = home.y + 9;
            Object.assign(state, {line, top: home.y - 1, horizon: line - Math.round(H * 0.19), extra: 12});
            // How far down the camera goes. In a high window it is less, or it would have to race.
            state.dive = Math.round(Math.min(line + H * 0.38, Math.max(line + 40, 219)));
            state.deep = Math.round(H * 0.9);  // From here on the water is dark
            state.stand = Math.round(clamp(Math.max(mine.w, theirs.w) * 0.42 + 5, 16, W * 0.32));  // Half as wide as the rock on top
            state.shade = stage.mix(colors.cap[2], '#041322', 0.4);
            state.lamp = {x: Math.round(W * 0.82), y: Math.round(state.horizon * (light ? 0.24 : 0.36)), r: Math.round(clamp(H / (light ? 17 : 11), 8, 24))};
            state.swell = (x, clock) => Math.round(1.3 + Math.sin(x * 0.07 + clock * 0.0016) * 0.9 + Math.sin(x * 0.031 - clock * 0.0011) * 0.9);
            // Both have to fit in their bubbles, and the two bubbles next to each other in the window.
            const most = Math.min(W * 0.235, H * 0.205);
            const fit = (mon) => { const need = Math.hypot(mon.w, mon.h) * 0.47 + 4, r = Math.round(clamp(need, 15, most)); return {r, scale: Math.min(1, (r - 4) / (need - 4))}; };
            [state.one, state.two] = [fit(mine), fit(theirs)];
            state.level = Math.round(H * 0.51 - Math.max(state.one.r, state.two.r));  // They float just above the back of the whale.
            state.touchX = Math.round(W / 2 + state.one.r - state.two.r);
            state.meet = {x: state.touchX, y: state.level};
            state.enter = {x: Math.round(Math.max(state.one.r + 2, home.x - state.stand - state.one.r * 0.9)), out: Math.round(Math.min(W - state.two.r - 2, home.x + state.stand + state.two.r * 0.9))};

            state.world = paintWorld(stage);
            state.dark = stage.sky(DEEP);
            const {reef, from} = paintReef(stage);
            [state.reef, state.reefTop] = [reef, from];
            const peak = (x) => 0.12 + 0.95 * noise(x / 24, 12) * noise(x / 60, 15) + 0.05 * noise(x / 5, 13) + (Math.abs(x / W - 0.45) < 0.2 ? 0.5 * Math.cos((x / W - 0.45) * 7.8) : 0);
            state.far = paint(stage, W, H * 1.5, (x, y) => (y > H * peak(x) ? [3, 22, 44] : null));  // Stone in the haze behind
            state.rays = [paintRays(stage, 20), paintRays(stage, 31)];
            state.clouds = [[0.36, 0.31, 0.4], [0.2, 0.62, 0.1], [0.3, 1.2, 0.56]].map(([size, x, y], i) => ({
                image: paintCloud(stage, Math.round(clamp(W * size, 40, 110)), i + 2), x: W * x, y: state.horizon * y, pace: 0.0006 + i * 0.0003,
            }));

            // Plants, animals and light
            const sets = [0.25, 0.55, 1].map((share, i) => colors.leaf.map((color) => (i < 2 ? stage.mix(color, colors.water[2 + i][1], share) : stage.mix(color, '#04142c', 0.72))));
            const grow = (one, tones) => ({...one, images: [4, 2].map((droop) => paintKelp(stage, one.long, tones, droop))});
            state.kelps = Array.from({length: Math.round(clamp(W / 26, 4, 14))}, (_, i) => grow({x: i % 2 ? random() * W * 0.22 : W * (0.78 + random() * 0.22), depth: H * (0.6 + random() * 0.3),
                long: H * (0.3 + random() * 0.25), beat: random() * 6}, sets[i % 3 ? 0 : 1]));
            state.closeKelps = (W < 180 ? [[0, 1.15, 0.7], [1, 1.25, 0.7]] : [[0.015, 1.15, 0.7], [0.985, 1.2, 0.7]]).map(([x, depth, long]) => grow({x: x * W, depth: depth * H, long: long * H, beat: x * 9}, sets[2]));
            const skin = (body, stripe, belly) => [0, 1].map((beat) => paint(stage, 9, 5, (x, y) => {
                const mark = FISH[y][beat && x > 6 ? 15 - x : x];
                return mark && mark !== '.' ? stage.rgb({b: body, s: stripe, w: belly, e: '#071126', t: stripe}[mark]) : null;
            }));
            state.fish = [skin('#ffd257', '#ff8a3c', '#fff3b8'), skin(stage.mix('#9fdcea', mine.color, 0.2), stage.mix(mine.color, 'white', 0.25), '#f4feff')];
            state.idle = Array.from({length: 7}, (_, i) => ({x: random() * W, y: 8 + random() * (H - line - 6), pace: (i % 2 ? 1 : -1) * (0.004 + random() * 0.005), beat: i}));
            state.school = Array.from({length: Math.round(clamp(W / 4.6, 30, 84))}, (_, i) => {
                const [angle, far] = [random() * Math.PI * 2, Math.sqrt(random())];
                return {x: W * 0.5 + Math.cos(angle) * far * Math.max(W * 0.36, 50), y: H * 0.5 + Math.sin(angle) * far * H * 0.24, beat: i};
            });
            state.glitter = Array.from({length: Math.round(W * 0.55)}, (_, i) => {
                const row = 1 + Math.floor(random() ** 1.3 * (line - state.horizon - 5)), under = i % 3;  // Most of it under the sun or the moon
                return {row, x: Math.round(under ? state.lamp.x + (random() - 0.5) * (8 + row * 1.2) : random() * W), long: 1 + Math.floor(row / 9 + random() * 3), beat: random() * 6};
            });
            state.snow = Array.from({length: Math.round(W * 0.2)}, () => ({x: random() * W, y: random() * H, near: 0.7 + random() * 0.7, beat: random() * 6}));
            const large = clamp(Math.min(H, W * 1.15) / 180, 0.6, 1.5), glowing = (color) => stage.mix(color, '#58ffe2', 0.22);  // No grey one
            state.jellies = [[W < H ? 0.48 : 0.085, W < H ? 0.07 : 0.26, 11, mine.color, 0.9], [0.94, 0.66, 9, theirs.color, 1.1]]
                .map(([x, y, size, color, near], i) => ({x: x * W, at: y * H, near, beat: i * 2.1, look: paintJelly(stage, Math.round(size * large), glowing(color))}));
            state.halos = [[state.one.r, mine.color], [state.two.r, theirs.color]].map(([r, color]) => halo(stage, r * 2.1, stage.mix(color, '#0a2a5c', 0.62), 0.42, r * 0.98));
            state.spark = halo(stage, H * 0.3, '#bdf3ff', 0.5);

            state.whale = paintWhale(stage);
            state.seat = state.crown[Math.round(state.touchX - state.one.r)] - Math.round(state.one.r * 0.9);  // Where the own bubble rests on its brow
            const list = (all) => all.map(stage.rgb);
            state.eyeCanvas = stage.canvas(Math.ceil(state.eye.r * 2.9) + 2, Math.ceil(state.eye.r * 2.5) + 2);
            state.eyeTones = {iris: list(['#03070f', '#23131a', '#5c2f1f', '#b06a28', '#f6c45a']), pale: list(['#5f93a6', '#2b5f7a']), lid: list(SKIN), white: [255, 255, 255],
                mine: stage.rgb(stage.mix(mine.color, 'white', 0.4)), theirs: stage.rgb(stage.mix(theirs.color, 'white', 0.4))};
            state.farWhale = paintFarWhale(stage);
            const free = Math.max(state.lamp.x - state.farWhale.width * 0.42, home.x + (theirs.isBall ? 11 : theirs.w / 2) + 3);
            state.farAt = {x: Math.round(Math.min(free, W - state.farWhale.width - 1)), y: state.horizon + Math.round(H * 0.035), scale: mine.isBall ? 0.32 : Math.min(1, (state.farWhale.width * 0.27) / Math.max(mine.w, mine.h, 14))};

            state.sprayCanvas = stage.canvas(Math.max(state.one.r, state.two.r) * 4 + 8, H * 0.55);
            state.drops = [throwDrops(stage, state.enter.x, 26, H * 0.04, state.one.r), throwDrops(stage, state.enter.out, Math.round(H * 0.34), H * 0.062, state.two.r * 1.6)];
            state.breath = Array.from({length: Math.round(clamp(W / 5, 34, 74))}, (_, i) => ({x: (hash(i, 40) - 0.5) * 2, slot: hash(i, 41), size: 1 + Math.floor(hash(i, 42) ** 2 * 6), beat: hash(i, 43) * 6, late: hash(i, 44) * 460}));
        },

        play(stage, t) {
            const {W, H, home, mine, theirs, ease, span, lerp, g, front, state} = stage, {one, two, line, dive, level, touchX, enter, seat, blow} = state;
            const under = (at) => dive * (glide(span(at, SINK, DEEPEST), 0.25, 0.3) - glide(span(at, LIFT, CALM), 0.28, 0.32)), cam = Math.round(under(t)), down = dive - cam;

            // Where the two are, as bubbles
            const since = Math.max(0, t - TOUCH), touching = t >= TOUCH && t < SETTLE + 60, whale = whaleAt(stage, t);
            const squeeze = touching ? (0.1 * (1 - Math.exp(-since / 70)) + 0.13 * Math.exp(-since / 330) * Math.sin(since / 62)) * (1 - span(t, SETTLE - 60, SETTLE + 60)) : 0;
            const sit = ease.in(span(t, SETTLE, SETTLE + 200)), press = t > SETTLE + 200 ? Math.exp(-(t - SETTLE - 200) / 190) * Math.cos((t - SETTLE - 200) / 58) * 0.13 + 0.03 : 0, bob = Math.sin(t * 0.004) * 1.2;
            // How deep they are. The first one is dragged down by its dive, and the second one rises faster and faster.
            const top = line - cam, bottom = level + dive - line, sunk = one.r * 0.95 * ease.out(span(t, DIVE, DIVE + 420));
            const first = {
                x: lerp(enter.x, touchX - one.r * (1 - squeeze * 0.9), ease.inOut(span(t, DIVE + 80, TOUCH - 100))) + Math.sin(t * 0.0032) * 2 * (1 - span(t, COME, TOUCH)) + (t > SETTLE ? whale.x - one.r * (sit * 0.07 + Math.max(0, press)) : 0),
                y: lerp(top + lerp(sunk, bottom, ease.inOut(span(t, DIVE + 60, DEEPEST))) + bob * span(t, COME - 100, COME + 200), seat + whale.y + down, sit),
                r: one.r * (t < DIVE + 330 ? 0.72 + 0.28 * ease.back(span(t, DIVE + 90, DIVE + 330)) : 1), beat: t * 0.006,  // It grows out of the splash.
            };
            const wobble = Math.exp(-Math.max(0, t - DIVE) / 420) * Math.sin((t - DIVE) / 58) * 0.12 + Math.sin(t * 0.005) * 0.02;
            Object.assign(first, {wide: 1 + wobble - squeeze + press, high: 1 - wobble + squeeze * 0.6 - press});
            if (touching) Object.assign(first, {flat: touchX, side: 1});
            const lift = ease.out(span(t, PUFF + 60, PUFF + 560)), kick = t > PUFF + 60 ? Math.exp(-(t - PUFF - 60) / 220) * Math.sin((t - PUFF - 60) / 50) * 0.14 : 0, fast = ease.inOut(span(t, LIFT, LIFT + 500)) * 0.09;
            const second = {
                x: t < TOUCH ? lerp(W + two.r + 8, touchX + two.r, ease.out(span(t, COME, TOUCH))) : lerp(touchX + two.r * (1 - squeeze * 0.9), enter.out, ease.inOut(span(t, LIFT, BREAK - 250))) + Math.sin(t * 0.007) * 1.5 * span(t, LIFT, LIFT + 400),
                y: top + lerp(bottom + bob * 0.8 - H * 0.07 * lift, two.r * 0.3, span(t, PUFF + 60, BREAK) ** 1.7),
                r: two.r, beat: t * 0.006 + 2, wide: 1 - squeeze - fast + kick, high: 1 + squeeze * 0.6 + fast - kick,
            };
            if (touching) Object.assign(second, {flat: touchX, side: -1});

            const near = t < DEEPEST ? first : {...second, push: 1 - ease.inOut(span(t, BREAK, BREAK + 500))};
            scenery(stage, cam, t, near, Math.abs(under(t) - under(t - 42)));
            if (cam < H * 0.5) farWhale(stage, cam, t);

            // The jellyfish make way for the whale when it sets off.
            for (const one of state.jellies) jelly(stage, one, one.x + Math.sin(t * 0.0008 + one.beat) * 4 + (one.x < W / 2 ? -1 : 0.6) * W * 0.24 * ease.in(span(t, GO - 200, GO + 900)), one.at + down * one.near - Math.sin(t * 0.0034 + one.beat - 1) * 2, t);
            const lit = span(cam, dive * 0.45, dive * 0.8);
            if (lit > 0) [first, second].forEach((it, i) => {
                g.globalAlpha = Math.round(lit * 6) / 6;
                if (!i || t > COME) g.drawImage(state.halos[i], Math.round(it.x - state.halos[i].width / 2), Math.round(it.y - state.halos[i].height / 2));
            });
            g.globalAlpha = 1;
            // Their light shows who is around them, and it wakes up.
            const glow = t > COME ? span(t, TOUCH - 60, WAKE + 260) : 0;
            if (glow > 0) drawWhale(stage, t, down, glow);
            if (touching && since < 760) {  // Light where they touch
                g.globalAlpha = since < 80 ? 0.5 : since < 300 ? 1 : since < 520 ? 0.6 : 0.3;
                g.drawImage(state.spark, Math.round(touchX - state.spark.width / 2), Math.round(level - state.spark.height / 2));
            }
            g.globalAlpha = 1;

            // The breath of the whale: it bursts out under the second bubble, lifts it, and streams behind it.
            if (t > PUFF && t < BREAK + 100) {
                const [bx, by] = [blow.x + whale.x, blow.y + whale.y + down];
                for (let i = 0; i < 22; i += 1) {  // A cloud that shoots up, and spreads under the bubble
                    const k = span(t, PUFF + i * 9, PUFF + 300 + i * 13), way = ((i * 0.618) % 1) * 2 - 1, wide = Math.sin(Math.min(1, k * 1.15) * Math.PI) * two.r * (0.3 - Math.abs(way) * 0.12);
                    if (k > 0 && k < 1 && wide > 0.8) puff(stage, bx + way * two.r * (0.1 + 0.95 * ease.in(k)), by - ease.out(k) * two.r * (0.85 - Math.abs(way) * 0.3), wide);
                }
                for (let i = 0; i < 26; i += 1) {
                    const k = span(t, PUFF + (i % 13) * 9, PUFF + 330 + (i % 13) * 22), way = (hash(i, 50) - 0.5) * 2;
                    if (k > 0 && k < 1) pearl(stage, bx + way * two.r * (0.25 + 0.95 * ease.out(k)) - 2, by - 2 - ease.out(k) * two.r * (1.25 - Math.abs(way) * 0.65) - 2, Math.max(1, Math.round((3 + hash(i, 51) * 6) * (1 - k * 0.45))), i % 3 ? front : g);
                }
                for (const {x, slot, size, beat, late} of state.breath) {
                    const age = span(t, PUFF + late, PUFF + 520 + late);
                    if (age <= 0) continue;
                    const y = lerp(Math.min(by, H + 8), second.y + two.r * 0.75 + slot * H * 0.5, ease.out(age)) - (1 - slot) * 8 * Math.sin(age * 3);
                    if (y > line - cam + 3) pearl(stage, lerp(Math.min(bx, second.x + 8), second.x + x * two.r * (0.4 + slot * 0.6), ease.out(age)) + Math.sin(t * 0.012 + beat) * 3 * age, y, size, size % 2 ? g : front);
                }
            }

            // The player's own Pokémon
            const inside = (mon, {scale}, {x, y}, more) => stage.pokemon(mon, Math.round(x), Math.round(y) + (mon.h * scale) / 2 - (more.up || 0), {scale, ...more});
            const hops = (at, ...times) => times.reduce((sum, from) => sum + Math.sin(span(at, from, from + 210) * Math.PI), 0);
            if (t < DIVE) {
                const hop = Math.sin(span(t, HOP, HOP + 230) * Math.PI), crouch = Math.sin(span(t, LEAP - 130, LEAP + 40) * Math.PI), way = span(t, LEAP, DIVE);
                const high = Math.min(H * 0.24, Math.max(4, home.y - mine.h - 4)), wave = Math.sin(span(t, HOP + 240, LEAP - 120) * Math.PI * 2) * 7;
                const [x, y] = [lerp(home.x, enter.x, way), way ? lerp(home.y, line + (mine.h * one.scale) / 2, way) - Math.sin(way * Math.PI) * high : home.y - hop * 6];
                shadow(stage, home.x, mine.w * 0.7 * (1 - hop * 0.3) * (1 - way), cam);
                stage.pokemon(mine, x, y - cam, {scale: lerp(1, one.scale, ease.in(way)), degrees: way ? -26 * ease.in(way) : wave, wide: 1 + crouch * 0.12, high: 1 - crouch * 0.16, flip: t > HOP + 100 && t < LEAP - 130});
            } else if (first.y < H + first.r * 2 && first.x > -first.r * 2) {
                if (t > DIVE + 90) bubble(stage, first, stage.mix(mine.color, 'white', 0.25));
                // It turns to the other one, and looks up after it as the whale takes it along.
                inside(mine, one, first, {flip: t > COME + 180, up: hops(t, SETTLE - 330, GO + 160, GO + 380, GO + 600) * 3, degrees: t < DIVE + 300 ? -26 * (1 - span(t, DIVE, DIVE + 300)) : -7 * ease.inOut(span(t, GO, GO + 300))});
            }
            crown(stage, enter.x, line - cam, span(t, DIVE - 20, DIVE + 560), one.r * 0.8, H * 0.2, true);
            crown(stage, enter.x, line - cam, span(t, DIVE - 10, DIVE + 520), one.r * 0.8, H * 0.13, false);
            rain(stage, state.drops[0], t - DIVE + 20, cam);
            if (t > DIVE && t < DIVE + 1000) for (let i = 0; i < 34; i += 1) {  // Air that was dragged down: first all around it, then back up
                const k = span(t, DIVE + i * 5, DIVE + 330 + i * 18), angle = hash(i, 60) * Math.PI * 2, far = one.r * (0.35 + 0.75 * Math.min(1, k * 2.2)) * (0.8 + 0.4 * hash(i, 61));
                const y = first.y + Math.sin(angle) * far - ease.in(k) * H * 0.26;
                if (k > 0 && k < 1 && y > line - cam + 3) pearl(stage, first.x + Math.cos(angle) * far + Math.sin(k * 9 + i) * 2, y, Math.max(1, Math.round((2 + (i % 5)) * (1 - k * 0.5))), i % 3 ? front : g);
            }

            // The partner's
            if (t > COME && t < BREAK) {
                bubble(stage, second, stage.mix(theirs.color, 'white', 0.25));
                inside(theirs, two, second, {up: hops(t, SETTLE - 210, GO + 260) * 3});
            } else if (t >= BREAK) {
                const way = span(t, BREAK, LAND), high = Math.max(6, Math.min(H * 0.36, home.y - theirs.h - 4 - H * 0.1)), size = theirs.isBall ? 0.5 : 1;  // Without sprites, the engine shows a small ball in the end.
                const flat = t > LAND ? Math.exp(-(t - LAND) / 110) * Math.cos((t - LAND) / 62) * 0.2 : 0;
                const [x, y] = [lerp(enter.out, home.x, way), lerp(line + theirs.h * two.scale * 0.5, home.y, way) - Math.sin(way ** 0.8 * Math.PI) * high];
                crown(stage, enter.out, line - cam, span(t, BREAK - 30, BREAK + 700), two.r, H * 0.34, true);
                shadow(stage, home.x, theirs.w * size * 0.7 * way ** 2, cam);
                stage.pokemon(theirs, x, y - cam, {scale: lerp(two.scale, size, ease.out(way)), degrees: way < 1 ? 16 * (1 - way) : 0, wide: 1 + flat, high: 1 - flat});
                crown(stage, enter.out, line - cam, span(t, BREAK - 10, BREAK + 640), two.r, H * 0.23, false);
                rain(stage, state.drops[1], t - BREAK + 20, cam);
                const spread = span(t, LAND, LAND + 300);
                if (spread > 0 && spread < 0.9) for (let i = 0; i < 8; i += 1) {  // Water shaken off by the landing
                    stage.dot(home.x + (i % 2 ? 1 : -1) * (theirs.w * size * 0.28 + spread * (6 + hash(i, 71) * 14)), home.y - 2 - (2 + hash(i, 70) * 7) * Math.sin(spread * Math.PI), state.colors.foam, 1 + (i % 3 ? 0 : 1), 1, front);
                }
            }
        },

        still(stage) { this.rest(stage, 0); },

        // The sea goes on, and far out the whale breathes, with the one that left on its back.
        rest(stage, t) {
            scenery(stage, 0, LENGTH + t);
            farWhale(stage, 0, LENGTH + t);
            shadow(stage, stage.home.x, stage.theirs.w * (stage.theirs.isBall ? 0.5 : 1) * 0.7, 0);
        },
    });
})();
