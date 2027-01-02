// Four seasons: one whole year passes around an old tree. The player's Pokémon spends the spring and the
// summer beside it. In autumn the wind takes all the leaves and carries it along, over the hill, and
// winter falls. There, in front of the low moon, the two meet in the snow. Then the new one walks home to
// the tree, and spring grows out of its footprints. The own one goes on to the ridge and looks back.
(() => {
    'use strict';

    const SHOW = {title: 'Four seasons', cell: 3, length: 6500, rate: 60}, LENGTH = SHOW.length;
    // When each part begins, in ms. The last one goes over the ridge when the words are already there.
    const AT = {green: 580, turn: 1400, gust: 1980, lift: 2200, peak: 2790, come: 2700, land: 3300, meet: 3500, near: 4080, part: 4360, ridge: 5020, tree: 5380, stand: 5330, moon: 5500, away: 10000, gone: 11400};

    // One picture is made of numbers, and every number has a color that changes with the year, as in old
    // games. That is how the light, the sky and the ground can change without a cut.
    const SKY = 14, CAP = 14, FAR = 16, MID = 19, MIST = 22, RIDGE = 23, GRASS = 27, FLOWER = 33, LITTER = 35, BARK = 36, SNOW = 41, CLOUD = 45, SUN = 48, COLORS = 50, LEAVES = 60;
    const DAY = {
        spring: {sky: ['#5fb0e8', '#8ccaf0', '#bbe2f4', '#e4f1ec', '#ffe9d2'], cap: ['#ffffff', '#cfdcf0'], far: ['#bccdea', '#a3b8dc', '#8fa6d0'], mid: ['#a5cfa9', '#86b698', '#6fa38f'], mist: '#dfeee4',
            ridge: ['#d2e88f', '#a6d57b', '#86c26e', '#6cab68'], grass: ['#e2f294', '#b2de70', '#8bca5e', '#69b156', '#569a5c', '#437d56'], litter: '#f9bfd4', snow: ['#ffffff', '#eaf2fd', '#c9d9f2', '#a5bbdf'], cloud: ['#ffffff', '#f6eef3', '#d7e0ef'], sun: ['#fffbe0', '#ffe9a6']},
        summer: {sky: ['#2b80d4', '#4699e2', '#71b8ee', '#a2d6f5', '#d6f0f4'], cap: ['#f2f8ff', '#b6cbe6'], far: ['#94badf', '#799fcd', '#648cbd'], mid: ['#5fab75', '#489266', '#397c5d'], mist: '#a6d8ce',
            ridge: ['#a8d95c', '#7ac04e', '#58a349', '#428a47'], grass: ['#cdea58', '#8ed048', '#61b442', '#429843', '#2f7e49', '#226644'], litter: '#61b442', snow: ['#ffffff', '#eaf2fd', '#c9d9f2', '#a5bbdf'], cloud: ['#ffffff', '#f0f6fc', '#c3d8ee'], sun: ['#ffffff', '#fff2a8']},
        autumn: {sky: ['#7d9cc6', '#b2b5c4', '#e8c69e', '#f8cd86', '#ffe6ac'], cap: ['#fff3e2', '#d8c0c0'], far: ['#c6b2ba', '#a996a8', '#8e7e9a'], mid: ['#d79c55', '#ba7e49', '#986545'], mist: '#f5d9a8',
            ridge: ['#efca68', '#d8a850', '#bb8846', '#9a6c44'], grass: ['#f6da76', '#dcb656', '#be9448', '#9c7644', '#806048', '#644c46'], litter: '#e8862c', snow: ['#ffffff', '#eef2fd', '#ccd8f0', '#a8bade'], cloud: ['#fff4dc', '#fbdcb4', '#d9b0a0'], sun: ['#fff6d0', '#ffd272']},
        winter: {sky: ['#7f97c6', '#a0b2d6', '#c6cfe4', '#efd3d2', '#ffd9b0'], cap: ['#fffaf4', '#c4cfe8'], far: ['#cdd3e8', '#b0badA', '#98a5cc'], mid: ['#bcc6e0', '#9eadce', '#8797be'], mist: '#f1dfe0',
            ridge: ['#cbbfae', '#aa9f98', '#8f8890', '#777588'], grass: ['#c8c09c', '#a8a084', '#8c8878', '#747270', '#686a78', '#545a72'], litter: '#8c7868', snow: ['#fffdf8', '#eef1fb', '#c8d4ee', '#9fb0d8'], cloud: ['#fbeef0', '#dcdbea', '#b6c0dc'], sun: ['#fff6e0', '#ffc488']},
        bark: ['#2b1d28', '#4b3233', '#6f4d3e', '#96704f', '#c09a69'], shade: '#1c3560',
        blossom: ['#8f4574', '#c36392', '#ea8db3', '#fab6cf', '#ffd8e6', '#fff5f8'], green: ['#1b4c3c', '#287044', '#3f9348', '#66b34e', '#98d05c', '#d0ec7e'],
        gold: ['#8c4a1c', '#bb6c1e', '#e0952a', '#f6ba3c', '#fdd862', '#fff2a4'], orange: ['#7a2c1c', '#ab441e', '#d86620', '#f29030', '#fdb44e', '#ffdc8c'], red: ['#5c1a28', '#8c262c', '#bd3a2e', '#e05a3a', '#f58a56', '#ffc28c'],
    };
    const NIGHT = {
        spring: {sky: ['#0b0e3c', '#141e5c', '#203a7e', '#36649e', '#82aec0'], cap: ['#cfe0f6', '#7893c6'], far: ['#4a669e', '#385287', '#2b4171'], mid: ['#2f5c78', '#234a66', '#1b3b56'], mist: '#5688a0',
            ridge: ['#62a08c', '#407e78', '#2d6468', '#21505a'], grass: ['#8cc48e', '#549a7c', '#377c6c', '#276460', '#1c4e54', '#153c48'], litter: '#d884ae', snow: ['#eaf0ff', '#bccbf2', '#8498d0', '#5a6cac'], cloud: ['#7ea2cc', '#4e74a8', '#33538a'], sun: ['#fffaf2', '#f4e0da']},
        summer: {sky: ['#051730', '#092a48', '#0f435e', '#1c6474', '#3a8f88'], cap: ['#8fbcd0', '#3f6a8a'], far: ['#2a5876', '#1f4864', '#173b56'], mid: ['#1c5a5a', '#14484e', '#0f3a43'], mist: '#2f7478',
            ridge: ['#4c9468', '#2f745c', '#205c52', '#174a48'], grass: ['#84c06a', '#469258', '#2c7550', '#1d5c4a', '#154a43', '#0f3939'], litter: '#2c7550', snow: ['#eaf0ff', '#bccbf2', '#8498d0', '#5a6cac'], cloud: ['#3f8090', '#28627a', '#1a4a64'], sun: ['#ffffff', '#e2f6e4']},
        autumn: {sky: ['#0a1422', '#13222e', '#2a3738', '#665538', '#c08a40'], cap: ['#dcc6a0', '#7f796c'], far: ['#4e5852', '#3d4744', '#2f3937'], mid: ['#6c5532', '#53432d', '#3f3529'], mist: '#8c6e40',
            ridge: ['#b88a3e', '#8c6936', '#685031', '#4e3e2d'], grass: ['#d8aa48', '#a8803c', '#806234', '#5e4a30', '#473a2c', '#332c26'], litter: '#d86a2a', snow: ['#eaf0ff', '#bccbf2', '#8498d0', '#5a6cac'], cloud: ['#a6804e', '#6a5b46', '#3c4342'], sun: ['#fff0c0', '#ffc062']},
        winter: {sky: ['#040a22', '#0a1638', '#142a58', '#26487e', '#5a86b4'], cap: ['#cfe0fa', '#6a86bc'], far: ['#3a5890', '#2c487e', '#223a6c'], mid: ['#4a68a0', '#38548c', '#2a4478'], mist: '#5c80b0',
            ridge: ['#6a7490', '#525c7c', '#40486a', '#323a5a'], grass: ['#707890', '#58607c', '#465070', '#384264', '#2e3858', '#242c4a'], litter: '#4c4a68', snow: ['#f0f6ff', '#c0d2f6', '#86a0d6', '#5872b2'], cloud: ['#40629a', '#2c4a80', '#1e3866'], sun: ['#ffffff', '#d8ecff']},
        bark: ['#0d0c1c', '#241f33', '#403648', '#695967', '#a18f94'], shade: '#050a26',
        blossom: ['#45225e', '#78397e', '#b4589c', '#e084ba', '#f8b4d4', '#ffe6f2'], green: ['#07242c', '#0d3a3a', '#175648', '#2b7856', '#54a266', '#9cd284'],
        gold: ['#5c2c2c', '#8e4a26', '#c4762a', '#eaa038', '#fbc85c', '#ffeca4'], orange: ['#4e1c30', '#80302e', '#b84e28', '#e27832', '#f8a24c', '#ffd28c'], red: ['#3a1230', '#661c36', '#9a2c38', '#cc4a40', '#ee7c58', '#ffb890'],
    };
    // When the colors of a season are all there
    const YEAR = [[0, 'spring'], [500, 'spring'], [1000, 'summer'], [1370, 'summer'], [1870, 'autumn'], [2540, 'autumn'], [3200, 'winter'], [4650, 'winter'], [5500, 'again'], [LENGTH, 'again']];
    // The tree in its own measure: 0, 0 is the foot of the trunk, and up is more. [[x, y, thickness], ...]
    const LIMBS = [
        [[1, 14, 18], [-2, 22, 15.5], [-5, 38, 13.5], [1, 58, 13], [2, 80, 11]],
        [[-9, 18, 9], [-25, 4, 6.5], [-50, 1, 1.5]], [[11, 18, 9], [30, 4, 7], [58, 0, 1.5]], [[-6, 12, 9], [-15, -2, 5.5], [-31, -6, 1.2]], [[7, 11, 10], [15, -4, 6], [35, -9, 1.2]], [[0, 10, 9], [1, -3, 5], [-5, -8, 1.5]],
        [[-3, 58, 9], [-26, 78, 7], [-60, 88, 5.5], [-96, 84, 3], [-126, 93, 0.6]],
        [[0, 70, 9], [-22, 100, 7], [-52, 120, 5], [-86, 128, 2.6], [-108, 141, 0.6]],
        [[1, 74, 8], [-6, 108, 6], [-22, 136, 3.4], [-30, 163, 0.6]],
        [[3, 72, 8], [16, 106, 6], [20, 136, 3.4], [36, 163, 0.6]],
        [[3, 68, 9], [28, 96, 7], [56, 118, 5], [82, 126, 2.6], [104, 140, 0.6]],
        [[4, 54, 9], [30, 72, 7], [66, 80, 5.5], [100, 94, 3], [132, 90, 0.6]],
    ];
    // Where the leaves are thick: [x, y, radius], those at the back first
    const LOBES = [
        [-114, 114, 20], [113, 114, 20], [-52, 104, 27], [54, 104, 27], [2, 118, 32], [-98, 116, 27], [98, 118, 27],
        [0, 152, 30], [-40, 146, 30], [42, 148, 29], [-78, 134, 28], [80, 136, 27],
        [-124, 94, 24], [126, 96, 23], [-96, 92, 26], [98, 92, 25], [-20, 124, 27], [26, 124, 26],
        [-60, 110, 27], [64, 112, 27], [-107, 134, 17], [106, 133, 17], [-134, 78, 15], [136, 80, 14], [-74, 84, 18], [78, 84, 17],
    ];
    const shape = (...rows) => new Int8Array(rows.flatMap((row, y) => [...row].flatMap((mark, x) => (mark === '#' ? [x - 1, y - 1] : []))));
    const TINY = [shape('...', '.#.')], SMALL = [shape('...', '.##', '.#.'), shape('...', '##.', '.#.'), shape('.#.', '.##')];
    const LEAF = [shape('.##', '###', '##.'), shape('##.', '###', '.##'), shape('.#.', '###', '.##'), shape('.##', '###', '.#.'), ...TINY];
    const BIG = [new Int8Array([0, -2, -1, -1, 0, -1, 1, -1, -2, 0, -1, 0, 0, 0, 1, 0, 2, 0, -1, 1, 0, 1, 1, 1, 0, 2])];

    const pack = ([r, g, b]) => ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;
    const smooth = (k) => k * k * (3 - 2 * k);
    const hop = (k) => (k > 0 && k < 1 ? 4 * k * (1 - k) : 0);

    // A soft line through points of any number of values, k from 0 to 1
    function along(points, k) {
        const at = Math.min(points.length - 1.0001, Math.max(0, k * (points.length - 1))), i = Math.floor(at), f = at - i;
        const [a, b, c, d] = [points[Math.max(0, i - 1)], points[i], points[i + 1], points[Math.min(points.length - 1, i + 2)]];
        return b.map((p, n) => p + 0.5 * f * (c[n] - a[n] + f * (2 * a[n] - 5 * p + 4 * c[n] - d[n] + f * (3 * (p - c[n]) + d[n] - a[n]))));
    }

    // Hills that come from a table of chance: 0 to 1, soft, the same at the same place
    function makeNoise(random) {
        const table = new Float32Array(4096).map(random);
        const at = (x, y) => table[(x * 73 + y * 1259) & 4095];
        return (x, y = 0) => {
            const [i, j] = [Math.floor(x), Math.floor(y)], [u, v] = [smooth(x - i), smooth(y - j)];
            return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v;
        };
    }

    // Where things are, for a window of any size
    function measure(stage) {
        const {W, H, home, clamp, mine, theirs} = stage;
        const u = H / 240, base = home.y - Math.round(8 * u);
        // The trunk stands beside the place of the Pokémon, so that neither of them hides the other.
        const cx = Math.round(home.x - clamp(W * 0.155, 36, 64 * u));
        const sy = (base - 5 * u) / 176, wide = Math.min(150 * sy, W * 0.66), half = wide - cx < 20 * u ? Math.min(wide, cx - 3 * u) : wide, sx = half / 150;
        const ridge = (x) => home.y - 30 * u + 2.2 * u * Math.sin(x / (52 * u) + 1.4) + u * Math.sin(x / (17 * u));
        const top = cx + (home.x - cx) * 0.4, crest = (x) => home.y - 19 * u + Math.min(22 * u, W * 0.075) * Math.min(1.6, ((x - top) / (W * 0.5)) ** 2);
        const sun = {r: Math.round(Math.min(50 * u, W * 0.27))};
        sun.x = Math.round(Math.min(home.x + 96 * u, W - sun.r - 5));
        sun.y = Math.round(ridge(sun.x) - sun.r * 0.55);
        // The two meet right in front of it, the new one on the side of the tree, so that nobody stands in the
        // way of the other later. If there is no room for both, the larger one stands further back.
        const gap = 7 * u, room = Math.min(2.25 * sun.r, W * 0.63) - gap, [small, big] = [Math.min(mine.w, theirs.w), Math.max(mine.w, theirs.w)];
        const back = clamp((room - small) / big, 1 - 0.28 * clamp((1 - small / big) / 0.6), 1), both = Math.min(1, room / (small + big * back));
        const sizes = [mine, theirs].map((mon) => both * (mon.w === big ? back : 1)), all = mine.w * sizes[0] + theirs.w * sizes[1] + gap;
        const middle = clamp(Math.max(sun.x + 2 * u, home.x + all / 2), all / 2 + 2, W - all / 2 - 2);
        const spot = (x, scale) => ({x: Math.round(x), y: Math.round(Math.max(crest(x) + 3 * u, home.y - (7 + 14 * (1 - scale)) * u)), scale});
        // On the ridge, far away. A little one must not become a speck there.
        const far = (mon, x) => { const scale = clamp((22 * u) / Math.max(mon.w, mon.h), 0.5, 0.75), side = (mon.w * scale) / 2 + 2, at = Math.round(clamp(x, side, W - side)); return {x: at, y: Math.round(ridge(at)) + 2, scale}; };
        const spots = {
            theirs: spot(middle - all / 2 + (theirs.w * sizes[1]) / 2, sizes[1]), mine: spot(middle + all / 2 - (mine.w * sizes[0]) / 2, sizes[0]),
            home: {x: home.x, y: home.y, scale: 1}, stand: {x: home.x, y: home.y, scale: theirs.isBall ? 0.5 : 1}, first: far(theirs, sun.x - sun.r * 0.42), last: far(mine, sun.x + sun.r * 0.6),
        };
        return {u, cx, base, sx, sy, sr: Math.sqrt(Math.min(sx, sy) * sy), half, ridge, crest, sun, spots};
    }
    // Where the two are on the ground: the middle of the feet, the size, and how high they are in a hop.
    // Over the snow to the ridge and back: what is far away is small, and there it seems slower.
    function between(from, to, k) {
        const scale = from.scale * (to.scale / from.scale) ** k, share = Math.abs(to.scale - from.scale) < 0.02 ? k : (scale - from.scale) / (to.scale - from.scale);
        return {x: from.x + (to.x - from.x) * share, y: from.y + (to.y - from.y) * share, scale};
    }
    const since = (T, from, to) => Math.min(1, Math.max(0, (T - from) / (to - from)));
    const timeHome = (k) => AT.part + 40 + (AT.stand - AT.part - 40) * k;  // When the new one has come this far on its way home
    const HOME = 5, COME = 4, GO = 4;  // Hops
    // At the end of the meeting they lean to each other.
    const lean = (T) => smooth(since(T, AT.near, AT.near + 180)) - smooth(since(T, AT.part - 60, AT.part + 40));

    function theirsAt({spots, u}, T) {
        const close = lean(T), turn = T < AT.part + 40 ? 1 : 0;  // It looks to the right until it goes home.
        if (turn) {
            const k = since(T, AT.come, AT.meet), spot = between(spots.first, spots.theirs, k);
            return {...spot, x: spot.x + close * 2 * u, turn, roll: (k - 1) * 360 + close * 14, up: hop((k * COME) % 1) * 7 * u * spot.scale + hop(since(T, 3790, 4000)) * 6 * u, pace: k < 1 ? (k * COME) % 1 : since(T, 4000, 4200)};
        }
        const k = since(T, AT.part + 40, AT.stand), spot = between(spots.theirs, spots.stand, k);
        return {...spot, turn, roll: -360 * Math.max(1, Math.round((spots.theirs.x - spots.home.x) / 46)) * k, up: hop((k * HOME) % 1) * 8 * u + hop(since(T, 5660, 5920)) * 11 * u, pace: k < 1 ? (k * HOME) % 1 : T < 5920 ? since(T, AT.stand, 5600) : since(T, 5920, 6120)};
    }

    // It looks to the left, to the tree and to the other one. Only when it walks it turns to the right.
    function mineAt({spots, u}, T) {
        const {mine, last} = spots, k = since(T, AT.part + 90, AT.ridge), close = lean(T), over = since(T, AT.away, AT.gone);
        const spot = between(mine, last, k), up = hop(since(T, 3560, 3770)) * 6 + hop((k * GO) % 1) * 7 + (hop(since(T, 5140, 5330)) + hop(since(T, 5350, 5540)) + hop(since(T, AT.away - 1100, AT.away - 770))) * 13 + hop((over * 3) % 1) * 7;
        return {
            ...spot, x: spot.x - close * 2 * u + over * 6 * u, turn: (T > AT.part && T < AT.ridge + 60) || T > AT.away - 300 ? 1 : 0, roll: 360 * (k + over) - close * 14, up: up * u * spot.scale, down: over,
            pace: T < 3560 ? since(T, AT.land, AT.land + 220) : k === 0 ? since(T, 3770, 3970) : k < 1 ? (k * GO) % 1 : T < 5140 ? since(T, AT.ridge, AT.ridge + 120) : since(T, 5540, 5740),
        };
    }
    // The land, painted once in numbers, and beside it the same land under snow
    function paintLand(stage, s) {
        const {W, H, home, random, dither, clamp} = stage, {u, cx, base, half, ridge, noise, sun, spots} = s;
        const land = s.land = new Uint8Array(W * H), snow = s.snow = new Uint8Array(W * H);
        s.settle = new Uint16Array(W * H).fill(65535);
        s.melt = new Uint16Array(W * H);
        const peaks = [[0.2, 76, 74], [1.02, 80, 62], [0.4, 60, 70], [0.03, 50, 60], [0.57, 56, 56], [0.29, 38, 46], [0.66, 30, 36]].map(([x, high, wide]) => [x * W, high * u, wide * u * Math.max(0.7, W / H / 1.64)]);
        const smoothCrest = s.crest, crest = s.crest = (x) => smoothCrest(x) + 1.6 * u * noise(x / (13 * u), 7);
        // Spring grows out of the steps of the new one, and from the tree when it gets there.
        const steps = [0, 1, 2, 3, 4, 5].map((n) => ({...theirsAt(s, timeHome(n / 5)), t: timeHome(n / 5)}));
        const thaw = (x, y) => {
            let first = 65000;
            // It goes home with the new one. Where the own one goes, it is winter a little longer.
            const rough = 0.75 + noise(x / (15 * u), y / (6 * u)) * 0.5;
            for (const step of steps) first = Math.min(first, step.t + 25 + 9.5 * rough * Math.hypot((x - step.x) * (x > step.x ? 1.8 : 1), (y - step.y) * 2.6) / u);
            return Math.min(first, AT.stand + 41 * Math.sqrt(Math.hypot(x - home.x, (y - home.y) * 1.6) / u));
        };
        const toned = (value, count, x, y, soft = 0.55) => Math.min(count - 1, Math.max(0, Math.floor(value + 0.5 + (dither(x, y) - 0.5) * soft)));
        // Where the low moon shines, the snow is bright.
        const lit = (x, y) => Math.max(0, 1 - Math.hypot((x - sun.x) / (sun.r * 1.9), (y - spots.mine.y) / (34 * u))) ** 1.4;
        for (let x = 0; x < W; x += 1) {
            const line = Math.round(ridge(x)), near = Math.round(crest(x));
            // Where the sun goes down, the way is open between the mountains.
            const aside = Math.max(0, Math.abs(x - sun.x) - sun.r * 1.04 + (noise(x / (6 * u), 33) - 0.5) * 9 * u);
            const woods = Math.round(line - Math.min(aside * 0.42, 9 * u + 13 * u * noise(x / (44 * u), 3) + 5 * u * noise(x / (13 * u), 5) + 2.4 * u * Math.abs(Math.sin(x / (2.1 * u))) * noise(x / 5, 9))), last = H - line;
            for (let y = 0; y < H; y += 1) {
                const i = y * W + x;
                let [color, white] = [toned(((y / (home.y - 40 * u)) * (SKY - 1)) - 0.5, SKY, x, y, 0.9), 0];
                if (y < woods) {
                    let own = null;  // The last one is in front.
                    for (const [px, high, wide] of peaks) if (y >= line - Math.min(aside * 1.15, high * (1 - Math.abs(x - px) / wide) + (noise(x / (5 * u), px) - 0.5) * 7 * u)) own = {px, high, top: line - high};
                    if (own) {
                        // The left side of a mountain has light, up to a spine that winds down from its top.
                        const down = y - own.top, spine = own.px + (noise(down / (7 * u), own.px + 3) - 0.35) * down * 0.55;
                        const bright = x < spine, capped = down < own.high * 0.36 + (noise(x / (3.2 * u), own.px + 9) - 0.5) * 16 * u;
                        color = capped ? CAP + (bright ? 0 : 1) : FAR + (bright ? toned(noise((x + y) / (5 * u), 21) * 1.4 - 0.2, 2, x, y) : 2);
                        if (!capped && y > line - 22 * u && dither(x, y) < (y - line + 22 * u) / (26 * u)) color = MIST;
                    }
                } else if (y < line) {
                    const down = y - woods;
                    color = MID + (down < 1.5 * u ? 0 : toned(0.5 + down / (9 * u) + noise(x / 4, y / 4) * 0.8 - 0.4, 3, x, y));
                    if (dither(x, y) < (y - line + 9 * u) / (10 * u)) color = MIST;
                } else if (y < near) {
                    const down = y - line, fold = noise((x - down * 1.4) / (17 * u), down / (22 * u));
                    color = RIDGE + (down < 1 ? 0 : toned(0.4 + down / (17 * u) + fold * 1.8 - 0.6, 4, x, y));
                    white = SNOW + (down < 2 ? 0 : toned(0.55 + down / (24 * u) + fold * 1.9 - 0.5 - 1.5 * lit(x, y), 4, x, y));
                } else {
                    const down = y - near, deep = down / (H - near), wide = 5 + 16 * deep;
                    const wave = noise(x / (wide * 2.2 * u), y / ((2 + 6 * deep) * u));
                    let value = 0.9 + deep * 1.7 + wave * 1.5 - 0.6;
                    // The shade of the crown, with spots of light in it
                    const under = Math.hypot((x - cx) / (half * 0.86), (y - base - 5 * u) / (15 * u));
                    if (under < 1) value += (1 - under) * 3.2 * (noise(x / (6 * u), y / (2.4 * u)) > 0.7 ? 0.2 : 1);
                    color = GRASS + (down < 1 ? 0 : toned(value, 6, x, y));
                    white = SNOW + (down < 1 ? 0 : toned(0.45 + wave * 1.2 + (under < 1 ? (1 - under) * 1.8 : 0) + deep * 0.7 - 0.3 - 1.5 * lit(x, y), 4, x, y));
                }
                land[i] = color;
                snow[i] = white;
                if (!white) continue;
                // Winter comes over the ridge, as one line that runs down to the front edge of the window.
                const soft = noise(x / (26 * u), y / (10 * u)), grain = dither(x, y) * 24;
                s.settle[i] = 2600 + 640 * ((y - line) / last) ** 0.75 + soft * 130 + grain;
                s.melt[i] = thaw(x, y) + (soft - 0.5) * 110 + grain;
                // It gets to the ridge last.
                if (y < near) s.melt[i] = Math.max(s.melt[i], 5480 + 430 * (near - y) / Math.max(1, near - line) + soft * 90);
            }
        }
        // Grass, flowers and what falls from the tree, larger the nearer they are
        const put = (x, y, color) => { if (x >= 0 && x < W && y > crest(x) + 1 && y < H) land[y * W + x] = color; };
        for (let i = 0; i < W * 1.7; i += 1) {
            const x = Math.floor(random() * W), deep = random() ** 0.8, y = Math.round(crest(x) + 3 + deep * (H - crest(x) - 3)), tall = Math.round((1 + deep * 3.4) * u + random());
            const dark = Math.min(5, land[Math.min(H - 1, y) * W + x] - GRASS + 1);
            if (dark < 0) continue;
            for (let n = 0; n < tall; n += 1) { put(x, y - n, GRASS + Math.max(0, dark - 2)); if (n < tall - 1) put(x + 1, y - n, GRASS + dark); if (tall > 3 && n < tall - 2) put(x - 2, y - n, GRASS + Math.max(0, dark - 1)); }
        }
        for (let i = 0; i < W * 0.9; i += 1) {
            const x = Math.round(cx + (random() + random() - 1) * half * 1.15), y = Math.round(base - 4 * u + random() * 30 * u);
            put(x, y, LITTER); if (i % 3) put(x + 1, y, LITTER);
        }
        for (let patch = 0; patch < 15; patch += 1) {
            const px = random() * W, py = crest(px) + (8 + random() * 58) * u;
            for (let i = 0; i < 9; i += 1) {
                const x = Math.round(px + (random() - 0.5) * 34 * u), y = Math.round(py + (random() - 0.5) * 9 * u), color = FLOWER + (patch % 3 === 2 ? 1 : 0);
                put(x, y + 1, GRASS + 4); put(x, y, color);
                if (y > home.y - 4 * u) { put(x - 1, y, color); put(x + 1, y, color); put(x, y - 1, color); put(x, y + 2, GRASS + 4); put(x, y, FLOWER + 1); }
            }
        }
        // What grows where the new one steps
        steps.forEach((step, n) => {
            for (let i = 0; i < 7; i += 1) {
                const x = Math.round(step.x + (random() - 0.5) * 17 * u), y = Math.round(step.y + (random() - 0.35) * 6 * u), color = FLOWER + (n + i) % 2;
                put(x, y + 1, GRASS + 4); put(x, y + 2, GRASS + 4); put(x - 1, y, color); put(x + 1, y, color); put(x, y - 1, color); put(x, y + 1, color); put(x, y, FLOWER + (n + i + 1) % 2);
            }
        });
        // Little firs under the ridge, away from where the two meet
        for (let i = 0; i < W / 13; i += 1) {
            const x = Math.round(random() * W), foot = Math.round(ridge(x) + 2 * u + random() * 5 * u), tall = Math.round((8 + random() * 7) * u);
            if (Math.abs(x - sun.x) < sun.r * 1.12 || Math.abs(x - home.x) < 26 * u) continue;
            for (let y = 0; y < tall; y += 1) {
                const wide = Math.round(((y % Math.max(3, Math.round(4 * u))) * 0.5 + y * 0.24));
                for (let dx = -wide; dx <= wide; dx += 1) {
                    const [cx0, cy0] = [x + dx, foot - tall + y];
                    if (cx0 < 0 || cx0 >= W || cy0 >= crest(cx0)) continue;
                    const n = cy0 * W + cx0;
                    land[n] = MID + (dx < 0 && y % 4 < 2 ? 1 : 2);
                    snow[n] = y % Math.max(3, Math.round(4 * u)) > 1 && dx < wide - 1 ? SNOW + (dx < 0 ? 0 : 2) : MID + 2;
                    s.settle[n] = 2640 + noise(x, y) * 130;
                    s.melt[n] = 5640 + noise(x, y + 5) * 260;
                }
            }
        }
    }
    // The trunk and the branches. Each cell keeps how much light it gets, and from which side.
    function paintTree(stage, s) {
        const {W, H, random, clamp} = stage, {cx, base, sx, sy, sr, noise, land, snow} = s;
        const high = new Float32Array(W * H), light = new Float32Array(W * H), side = new Float32Array(W * H);
        const bark = s.bark = new Uint8Array(W * H);
        const limb = (points, order) => {
            const cells = points.map(([x, y, r]) => [cx + x * sx, base - y * sy, Math.max(0.5, r * sr)]);
            const long = cells.reduce((sum, [x, y], i) => sum + (i ? Math.hypot(x - cells[i - 1][0], y - cells[i - 1][1]) : 0), 0), steps = Math.ceil(long * 1.6);
            for (let i = 0; i <= steps; i += 1) {
                const [x, y, r] = along(cells, i / steps), [x2, y2] = along(cells, Math.min(1, i / steps + 0.01)), [x1, y1] = along(cells, Math.max(0, i / steps - 0.01));
                const far = Math.hypot(x2 - x1, y2 - y1) || 1, [nx, ny] = [-(y2 - y1) / far, (x2 - x1) / far];
                for (let dy = -Math.ceil(r); dy <= r; dy += 1) for (let dx = -Math.ceil(r); dx <= r; dx += 1) {
                    if (Math.hypot(dx, dy) > Math.max(r, 0.6)) continue;
                    const [px, py] = [Math.round(x + dx), Math.round(y + dy)], n = py * W + px;
                    if (px < 0 || px >= W || py < 0 || py >= H || (order > 5 && r < 2.2 && !(s.crown[n] && s.crown[n - 2 * W] && s.crown[n - 2] && s.crown[n + 2]))) continue;  // No twig stands out of the leaves.
                    const across = Math.max(-1, Math.min(1, (dx * nx + dy * ny) / Math.max(r, 1))), z = Math.sqrt(1 - across * across) * r + 0.2;
                    if (z < high[n]) continue;
                    high[n] = z;
                    bark[n] = r < 2.2 ? 2 : 1;
                    // Long furrows along the wood
                    const furrow = r > 2.5 ? (noise(across * r * 0.55 + order * 9, i / 13) - 0.5) * 2.6 : 0;
                    light[n] = 1.9 - across * ny * 1.5 + furrow - (r < 1.4 && stage.light ? 0.7 : 0);
                    side[n] = across * nx * 1.7;
                }
            }
        };
        LIMBS.forEach(limb);
        // Twigs, thinner and thinner, more up than down
        const twig = (x, y, angle, long, r, level, order, first = angle) => {
            angle = clamp(angle, first - 1, first + 1);  // It never curls back.
            if (Math.sin(angle) < -0.2) long *= 0.5;
            const bend = angle + (random() - 0.5) * 0.7, mid = [x + Math.cos(angle) * long * 0.5, y + Math.sin(angle) * long * 0.5, r * 0.75], end = [mid[0] + Math.cos(bend) * long * 0.5, mid[1] + Math.sin(bend) * long * 0.5 + long * 0.06, r * 0.4];
            if (!LOBES.some(([lx, ly, wide]) => Math.hypot(end[0] - lx, (end[1] - ly) * 1.15) < wide + 3)) return;
            if (Math.hypot(cx + end[0] * sx - s.sun.x, base - end[1] * sy - s.sun.y) < s.sun.r + 4) return;  // The moon stays free.
            limb([[x, y, r], mid, end], order);
            if (level) for (const way of [-1, 1, random() < 0.5 ? -0.4 : 0.5]) {
                const from = random() < 0.5 ? mid : end;
                twig(from[0], from[1], bend + way * (0.45 + random() * 0.45), long * (0.5 + random() * 0.25), r * 0.55, level - 1, order + 1, first);
            }
        };
        LIMBS.slice(6).forEach((points, i) => {
            for (let at = 0.42; at <= 1; at += 0.145) {
                const [x, y, r] = along(points, at), [x1, y1] = along(points, at - 0.05), way = Math.atan2(y - y1, x - x1);
                twig(x, y, way + (Math.round(at / 0.145) % 2 ? 1 : -1) * (0.55 + random() * 0.4) * (at > 0.95 ? 0.4 : 1), 25 + random() * 12, Math.min(2.6, r * 0.6), sx < 0.65 ? 1 : 2, i * 7 + 11);
            }
        });
        // An old scar in the trunk, where a branch once was
        const [hx, hy] = [Math.round(cx - 3 * sx), Math.round(base - 52 * sy)];
        for (let dy = -7; dy <= 7; dy += 1) for (let dx = -5; dx <= 5; dx += 1) {
            const far = Math.hypot(dx / (4.2 * sr), dy / (6 * sr)), n = (hy + dy) * W + hx + dx;
            if (far < 1.3 && bark[n]) light[n] = far < 0.8 ? -1.5 : light[n] + (dx > 0 ? 1 : -0.8);
        }
        // Only what hangs together with the trunk stays.
        const reached = [Math.round(base - 30 * sy) * W + Math.round(cx - 3 * sx)], held = new Uint8Array(W * H);
        held[reached[0]] = 1;
        while (reached.length) {
            const n = reached.pop();
            for (const step of [1, -1, W, -W, W + 1, W - 1, 1 - W, -1 - W]) if (bark[n + step] && !held[n + step]) { held[n + step] = 1; reached.push(n + step); }
        }
        for (let n = 0; n < bark.length; n += 1) if (!held[n]) bark[n] = 0;
        const list = [];
        for (let y = 1; y < H - 1; y += 1) for (let x = 0; x < W; x += 1) {
            const n = y * W + x;
            if (!bark[n]) continue;
            // A dark line on the side away from the light
            if (high[n] > 1.6 && (!bark[n + 1] || !bark[n + W])) light[n] -= 1.6;
            land[n] = BARK + 2;
            snow[n] = BARK + 2;
            s.settle[n] = 65535;
            list.push([n, light[n], side[n]]);
        }
        const settle = (n, tone, x, y) => { snow[n] = SNOW + tone; s.settle[n] = 2860 + noise(x / 7, y / 7) * 460; s.melt[n] = AT.tree - 330 + noise(x / 9, y / 9 + 40) * 330; };
        for (const [n] of list) {
            const [x, y] = [n % W, Math.floor(n / W)];
            if (bark[n - W] || y > base - 14 * sy) continue;  // Snow lies on what looks up.
            const thick = high[n] > 1.5;
            if (thick) { settle(n - W, 0, x, y); settle(n, 1, x, y); if (high[n] > 3.2) settle(n + W, 2, x, y); }
            else if (noise(x / 4, y / 4 + 9) > 0.36 && Math.hypot(x - s.sun.x, y - s.sun.y) > s.sun.r + 2) settle(n - W, 1, x, y);
        }
        // The low sun of winter lays the shadow of the whole tree over the snow.
        s.long = new Uint8Array(W * H);
        for (const [n] of list) {
            const up = base - Math.floor(n / W), x = Math.round(cx + (n % W - cx) * 0.9 - up * 0.75), y = Math.round(base + 2 + Math.max(0, up) * 0.36);
            for (let i = 0; i < 2; i += 1) if (x + i >= 0 && x + i < W && y > s.crest(x) + 1 && y < H) s.long[y * W + x + i] = 1;
        }
        s.wood = {at: Uint32Array.from(list, (entry) => entry[0]), light: Float32Array.from(list, (entry) => entry[1]), side: Float32Array.from(list, (entry) => entry[2])};
    }
    // Every leaf of the crown: its place, its light, and when it turns, flies and comes back as a blossom
    function growLeaves(stage, s) {
        const {W, H, random, clamp} = stage, {cx, base, sx, sy, half, noise} = s;
        const blobs = [], leaves = [], middle = base - 112 * sy, fork = base - 70 * sy;
        LOBES.forEach(([lx, ly, r], lobe) => {
            const [x0, y0, rx, ry] = [cx + lx * sx, base - ly * sy, r * sx * 1.04, r * sy * 0.8], count = 13;
            const own = Array.from({length: count}, (_, i) => {
                const far = Math.sqrt((i + 0.4) / count) * 0.84, angle = i * 2.4 + random() * 0.6 + lobe;
                return {x: x0 + Math.cos(angle) * far * rx, y: y0 + Math.sin(angle) * far * ry, r: (0.36 + random() * 0.12) * Math.sqrt(rx * ry), back: lobe < 7};
            }).sort((a, b) => a.y - b.y);
            for (const blob of own) {
                const far = Math.hypot((blob.x - cx) / half, (blob.y - fork) / (100 * sy));
                Object.assign(blob, {hue: noise(blob.x / (30 * sx), blob.y / (24 * sy) + 60) + (random() - 0.5) * 0.3, phase: random() * 6.3, bloom: AT.tree + far * 330 + random() * 50});
                const n = blobs.push(blob) - 1, step = 2;
                for (let gy = -blob.r; gy <= blob.r; gy += step) for (let gx = -blob.r; gx <= blob.r; gx += step) {
                    const [dx, dy] = [gx + (random() - 0.5) * 1.3, gy + (random() - 0.5) * 1.3];
                    if (Math.hypot(dx, dy) > blob.r) continue;
                    const [x, y] = [blob.x + dx, blob.y + dy], out = clamp(Math.hypot((x - cx) / half, (y - middle) / (66 * sy))), chance = random();
                    leaves.push({
                        blob: n, dx, dy, x, y, chance, form: Math.floor(random() * 4),
                        light: 2.5 - (dy / blob.r) * 1.25 - ((y - y0) / ry) * 1.15 - ((y - middle) / (70 * sy)) * 0.7 + (chance - 0.5) * 0.9 - (blob.back ? 0.9 : 0),
                        side: (dx / blob.r) * 0.8 + ((x - x0) / rx) * 0.9 + ((x - cx) / half) * 0.5,
                        green: AT.green + out * 200 + chance * 200, gold: AT.turn + (1 - out) * 330 + chance * 110, fly: AT.gust + clamp((x - cx) / half / 2 + 0.5) * 300 + chance * chance * 170,
                    });
                }
            }
        });
        // Leaves that nobody can see behind the others only cost time.
        const owner = new Int32Array(W * H).fill(-1), seen = new Uint8Array(leaves.length);
        leaves.forEach((leaf, n) => {
            const form = LEAF[leaf.form], [x, y] = [Math.round(leaf.x), Math.round(leaf.y)];
            for (let i = 0; i < form.length; i += 2) if (x + form[i] >= 0 && x + form[i] < W && y + form[i + 1] >= 0) owner[(y + form[i + 1]) * W + x + form[i]] = n;
        });
        for (const n of owner) if (n >= 0) seen[n] = 1;
        s.crown = Uint8Array.from(owner, (n) => (n < 0 ? 0 : 1));
        s.blobs = blobs;
        s.leaves = leaves.filter((leaf, n) => seen[n]);
        for (let n = W; n < W * (H - 1); n += 1) if (owner[n] < 0) {  // A hole of one cell is a small leaf.
            const near = [owner[n + 1], owner[n + W], owner[n - 1], owner[n - W]].filter((own) => own >= 0), x = n % W, y = Math.floor(n / W);
            if (near.length < 3) continue;
            const leaf = leaves[near[1]], blob = blobs[leaf.blob];
            s.leaves.push({...leaf, x, y, dx: x - blob.x, dy: y - blob.y, form: 4});
        }
        s.under = s.leaves.filter((leaf) => leaf.chance < 0.7 && !blobs[leaf.blob].back && Math.hypot(leaf.dx, leaf.dy) < blobs[leaf.blob].r * 0.8);
        for (const leaf of s.leaves) {
            // One long wave: it goes around the Pokémon, up over the hill, and far away over the ridge.
            leaf.from = clamp((leaf.x - cx) / half / 2 + 0.5) * 0.4;
            leaf.off = (random() + random() - 1) * 26 * s.u;
            leaf.long = 1330 * (1 - leaf.from) + random() ** 3 * 380;
        }
    }
    function load(stage) {
        const {W, H, home, light, rgb, mix, lerp, clamp, random, canvas, context, mine, theirs} = stage;
        const s = Object.assign(stage.state, measure(stage), {noise: makeNoise(random)});
        const {u, sun, cx, base, half, sy, spots} = s, set = light ? DAY : NIGHT;
        paintLand(stage, s);
        growLeaves(stage, s);
        paintTree(stage, s);
        for (const leaf of s.leaves) {  // Buds only sit on wood.
            const n = Math.round(leaf.y) * W + Math.round(leaf.x);
            leaf.bud = s.bark[n] || s.bark[n + 1] || s.bark[n + W] ? 4860 + leaf.chance * 400 : 99999;
        }

        const colors = (season, own, second) => {
            const sky = Array.from({length: SKY}, (_, i) => { const at = (i / (SKY - 1)) * 4, n = Math.min(3, Math.floor(at)); return mix(season.sky[n], season.sky[n + 1], at - n); });
            return [...sky, ...season.cap, ...season.far, ...season.mid, season.mist, ...season.ridge, ...season.grass, own, second, season.litter, ...set.bark, ...season.snow, ...season.cloud, ...season.sun].flatMap((color) => rgb(color));
        };
        // The flowers have the color of the Pokémon that is under the tree.
        const flower = (mon) => mix(mon.color, 'white', light ? 0.25 : 0.1);
        s.year = {spring: colors(set.spring, flower(mine), light ? '#ffffff' : '#ffe9f2'), summer: colors(set.summer, light ? '#ffe15a' : '#d8e07a', flower(mine)), autumn: colors(set.autumn, light ? '#d8642c' : '#c85a30', set.autumn.litter), winter: colors(set.winter, '#8c7868', '#8c7868'), again: colors(set.spring, flower(theirs), light ? '#ffffff' : '#ffe9f2')};
        s.shade = rgb(set.shade);
        s.now = new Float32Array(COLORS * 3);
        s.paint = new Uint32Array(COLORS * 3);  // As it is, in the shade, and in the glow of the sun
        s.leafPaint = ['blossom', 'green', 'gold', 'orange', 'red'].map((name) => Uint32Array.from(set[name], (color) => pack(rgb(color))));
        // Some petals and leaves have the colors of the two.
        s.petal = [...[2, 3, 4, 4, 5].map((n) => set.blossom[n]), flower(theirs)];
        s.autumn = [set.gold[4], set.gold[3], set.orange[3], set.red[3], set.orange[4], flower(mine)];
        s.white = pack([255, 255, 255]);
        s.rim = light ? '#fff6cf' : '#f2f8ff';
        s.snowDim = light ? '#dfe6f6' : '#8fa8dc';

        s.data = stage.g.createImageData(W, H);
        s.out = new Uint32Array(s.data.data.buffer);
        s.seen = new Uint8Array(W * H);
        s.cover = Uint8Array.from({length: 256 * 64}, (_, i) => { const [x, y] = [i & 255, i >> 8], at = (a) => s.noise(a / 32, y / 13 + 80); return 255 * (lerp(at(x), at(x + 256), 1 - x / 256) * 0.75 + s.noise(x / 9, y / 5 + 120) * 0.25); });

        // The dark seas of the moon
        if (!light) s.seas = Uint8Array.from({length: 81 * 81}, (_, i) => { const x = i % 80, y = Math.floor(i / 80); return s.noise(x / 13 + 300, y / 13) * 0.7 + s.noise(x / 5, y / 5 + 300) * 0.3 > 0.6; });

        // Clouds: round heaps on a flat foot, light from above
        s.clouds = Array.from({length: Math.round(4 + W / 160)}, (_, n) => {
            const size = (0.6 + random() * 0.8) * u, puffs = Array.from({length: 9}, (__, i) => { const side = Math.abs(i - 4) / 4; return [((i - 4) * 9.5 + random() * 6) * size, -(1 - side) * (6 + random() * 6) * size, (6 + (1 - side) * (6 + random() * 5)) * size]; });
            const cells = [];
            for (let y = Math.round(-28 * size); y <= 0; y += 1) for (let x = Math.round(-48 * size); x <= 50 * size; x += 1) {
                let best = -1;
                for (const [px, py, r] of puffs) { const far = Math.hypot(x - px, (y - py) * 1.15) / r; if (far < 1) best = Math.max(best, 0.4 - ((y - py) / r) * 0.6 - ((x - px) / r) * 0.25); }
                if (best > -1) cells.push([x, y, CLOUD + (best > 0.55 + (stage.dither(x + 64, y + 64) - 0.5) * 0.3 ? 0 : best > 0.2 && y < -2 * size ? 1 : 2)]);
            }
            return {cells, x: ((n + random() * 0.6) / 5) * W, y: Math.round((14 + ((n * 37) % 58) + random() * 8) * u), wide: 50 * size, high: 24 * size};
        }).filter((cloud) => {  // At the beginning and at the end the moon is free.
            const {x, y, r} = sunAt(stage, s, LENGTH);
            return [0, 700, LENGTH].every((T) => Math.abs(cloudAt(stage, cloud, T) - x) > cloud.wide + r + 3 || cloud.y < y - r - 2 || cloud.y - cloud.high > y + r + 2);
        });
        s.stars = light ? [] : Array.from({length: Math.round(W * 0.55)}, () => ({at: Math.floor(random() ** 1.4 * H * 0.6) * W + Math.floor(random() * W), phase: random() * 6.3, bright: random() < 0.18}));

        // The shapes of the two in cells, for their shadows, and clear pictures of them at every size
        s.shapes = new Map([mine, theirs].map((mon) => {
            const w = Math.max(1, Math.round(mon.w)), h = Math.max(1, Math.round(mon.h)), data = stage.pixels(mon.art);
            return [mon, {w, h, sizes: new Map(), on: Uint8Array.from({length: w * h}, (_, i) => data[(Math.floor(((Math.floor(i / w) + 0.5) / h) * mon.art.height) * mon.art.width + Math.floor((((i % w) + 0.5) / w) * mon.art.width)) * 4 + 3] > 100)}];
        }));
        // What is behind the ridge
        s.mask = canvas(W, H);
        const mask = context(s.mask);
        for (let x = 0; x < W; x += 1) mask.fillRect(x, Math.round(s.ridge(x)) + 1, 1, H);

        // The way of the wind: x, y, and how large things are there. The own one leaves it at the highest
        // point and floats down like a leaf. The leaves go on and on, out of the picture.
        const flight = Math.min(home.y - mine.h / 2 - 70 * u, H * 0.44), side = Math.max(4, mine.w / 2 + 2);
        const peak = [clamp(spots.mine.x + 2 * u, side, W - side), Math.max(flight, mine.h * 0.5 + 3)];
        const rise = [lerp(home.x, peak[0], 0.62) + 10 * u, lerp(home.y - mine.h / 2, peak[1], 0.5)];
        s.wind = [[cx - half, base - 104 * sy, 1], [cx - half * 0.55, home.y - 44 * u, 1], [home.x, home.y - mine.h / 2, 1], [...rise, 1], [...peak, 0.86], [lerp(peak[0], W, 0.5), peak[1] - 3 * u, 0.74], [W + 4 * u, peak[1] + 13 * u, 0.62], [W + 90 * u, peak[1] - 20 * u, 0.5]];
        const down = spots.mine.y - (mine.h * spots.mine.scale) / 2, sway = Math.max(0, Math.min(17 * u, W - side - spots.mine.x));
        s.flight = [[home.x, home.y - mine.h / 2], [...rise], [...peak], [spots.mine.x + sway, lerp(peak[1], down, 0.36)], [spots.mine.x - sway * 0.25, lerp(peak[1], down, 0.72)], [spots.mine.x, down]];
        const way = Array.from({length: 2060}, (_, i) => along(s.wind, Math.min(1, i / 2048)));
        [s.wayX, s.wayY, s.waySize] = [0, 1, 2].map((n) => Float32Array.from(way, (spot) => spot[n]));

        const four = () => [random(), random(), random(), random()];  // What makes each of them different
        s.flakes = Array.from({length: Math.round((W * H) / 520)}, four);
        s.fall = Array.from({length: Math.round(26 + W / 9)}, four);
        s.swirl = Array.from({length: 300}, four);
        // One foot after the other in the snow, and both where the own one lands
        const tracks = (way, mon, from, to) => [1, 2, 3, 4, 5, 6].map((n) => ({...way(s, lerp(from, to, n / 6)), t: lerp(from, to, n / 6), side: mon.isBall ? 0 : n % 2 ? 1 : -1}));
        s.prints = [...tracks(theirsAt, theirs, AT.come, AT.meet), ...(mine.isBall ? [0] : [-1, 1]).map((side) => ({...spots.mine, t: AT.land, side})), ...tracks(mineAt, mine, AT.part + 90, AT.ridge)];
        s.blades = Array.from({length: Math.round(W / 11)}, (_, n) => {  // In tufts, the highest at the sides of the window
            const middle = (n + random()) * 11, high = 8 + random() * 8 + 17 * Math.min(1, (Math.abs(middle - cx) / (W / 2)) ** 2.5);
            return Array.from({length: 7}, (__, i) => ({x: middle + (i - 3) * 1.3, tall: high * (1 - Math.abs(i - 3) * 0.13) * (0.75 + random() * 0.4) * u, lean: ((i - 3) * (2.4 + random() * 1.6) + (random() - 0.5) * 7) * u, tone: i % 3}));
        }).flat();
        // The first pictures of all take longer, so they are drawn here, where nobody sees them.
        for (const T of [5600, 5500, 2700, 42]) paint(stage, T);
        for (const {target, g} of stage.layers) g.clearRect(0, 0, target.width, target.height);
    }
    // Blossom, green, gold, and then the color that its part of the tree gets
    const hueOf = (leaf, blob, T) => (T < leaf.green ? 0 : T < leaf.gold ? 1 : T < leaf.gold + 170 + leaf.chance * 160 ? 2 : blob.hue > 0.62 ? 4 : blob.hue > 0.42 ? 3 : 2);

    // The colors of this moment
    function mixColors(stage, s, T) {
        let i = 0;
        while (i < YEAR.length - 2 && T >= YEAR[i + 1][0]) i += 1;
        const [[from, one], [to, two]] = [YEAR[i], YEAR[i + 1]], k = smooth(stage.span(T, from, to)), [a, b] = [s.year[one], s.year[two]];
        for (let c = 0; c < COLORS * 3; c += 1) s.now[c] = a[c] + (b[c] - a[c]) * k;
        // Under the snow, where nobody sees it, the ground is green again.
        if (T > 3800) for (let c = RIDGE * 3; c < BARK * 3; c += 1) s.now[c] = s.year.again[c];
        for (let c = 0; c < COLORS; c += 1) {
            const own = [s.now[c * 3], s.now[c * 3 + 1], s.now[c * 3 + 2]], toward = (n, share) => own.map((value, j) => value + (n[j] - value) * share);
            s.paint[c] = pack(own);
            s.paint[c + COLORS] = pack(toward(s.shade, 0.36));
            s.paint[c + COLORS * 2] = pack(toward([s.now[SUN * 3 + 3], s.now[SUN * 3 + 4], s.now[SUN * 3 + 5]], 0.34));
        }
    }

    // The way of the sun in one year: high in summer, and so low in winter that it touches the ridge
    function sunAt(stage, s, T) {
        const {span, lerp, ease, H, W} = stage, {cx, half, sun} = s;
        const right = Math.min(Math.max(sun.x, lerp(cx + half, W, 0.5)), W - sun.r * 0.5 - 4), spring = H * 0.26, summer = H * 0.13;
        const low = ease.inOut(span(T, 1700, 3350)) - ease.inOut(span(T, AT.moon, LENGTH)), high = T < 3350 ? lerp(spring, summer, Math.sin(span(T, 0, 1900) * Math.PI)) : spring;
        const x = lerp(right, sun.x, low);
        return {x, y: lerp(high, sun.y, low), r: sun.r * lerp(0.5, 1, low), side: lerp(0.95, 0.8, low)};
    }

    // The middle of a cloud. The year blows them along, and later there is hardly any wind.
    function cloudAt({W, span}, cloud, T) {
        const drift = W * (0.6 * smooth(span(T, -300, 3400)) + 0.2 * smooth(span(T, 4450, 6300))) + Math.max(0, T - 4450) * 0.0016, all = W + cloud.wide * 2;
        return (cloud.x + drift) % all - cloud.wide;
    }

    // The whole world at one moment. It only depends on T, so the end and what comes after it always fit.
    function paint(stage, T) {
        const {W, H, g, front, home, clamp, span, lerp, ease, dither, state: s} = stage;
        const {out, seen, land, snow, settle, melt, bark, paint: colors, wayX, wayY, waySize, u} = s;
        mixColors(stage, s, T);
        const cold = T > 2590 && T < 6300;
        for (let i = 0; i < out.length; i += 1) {
            let n = land[i];
            if (cold && T > settle[i]) {
                // The snow has an edge while it comes and goes, and the first grass is bright.
                if (T < melt[i]) n = snow[i] >= SNOW && settle[i] < 9999 && (T - settle[i] < 34 || melt[i] - T < 34) ? SNOW + 3 : snow[i];
                else if (T - melt[i] < 120 && n >= RIDGE && n < FLOWER) n = Math.max(n < GRASS ? RIDGE : GRASS, n - (T - melt[i] < 30 ? 5 : 1));
            }
            seen[i] = n;
            out[i] = colors[n];
        }
        const open = (x, y) => x >= 0 && x < W && y >= 0 && y < H && seen[y * W + x] < SKY;

        // Stars, clouds and the sun, only where the sky is
        const sun = sunAt(stage, s, T);
        for (const star of s.stars) if (seen[star.at] < SKY - 4) {
            const glow = Math.sin(T / 700 + star.phase);
            out[star.at] = star.bright && glow > 0.2 ? s.white : colors[glow > -0.6 ? CAP : CAP + 1];
        }
        const halo = sun.r * (1.75 + 0.2 * smooth(Math.min(span(T, 3500, 3900), 1 - span(T, AT.ridge, AT.moon))));
        for (let y = Math.floor(sun.y - halo); y <= sun.y + halo; y += 1) for (let x = Math.floor(sun.x - halo); x <= sun.x + halo; x += 1) {
            if (!open(x, y)) continue;
            const far = Math.hypot(x - sun.x, y - sun.y), i = y * W + x;
            if (far < sun.r) out[i] = colors[SUN + (far < sun.r - 1.5 && far + dither(x, y) * 3 < sun.r * 0.93 && !s.seas?.[(Math.floor(((y - sun.y) / sun.r) * 40 + 40) * 80 + Math.floor(((x - sun.x) / sun.r) * 40 + 40))] ? 0 : 1)];
            else if (far < halo && (1 - (far - sun.r) / (halo - sun.r)) ** 1.5 > dither(x, y)) out[i] = colors[seen[i] + COLORS * 2];
        }
        for (const cloud of s.clouds) {
            const left = Math.round(cloudAt(stage, cloud, T));
            for (const [dx, dy, tone] of cloud.cells) if (open(left + dx, cloud.y + dy)) out[(cloud.y + dy) * W + left + dx] = colors[tone];
        }
        // In summer the shadows of the clouds run over the hills.
        const summer = Math.min(span(T, 560, 900), 1 - span(T, 1550, 1900));
        if (summer > 0) {
            const limit = 255 * lerp(1, 0.53, summer), run = Math.round(T * 0.13 * u);
            for (let y = Math.floor(home.y - 48 * u); y < H; y += 1) for (let x = 0; x < W; x += 1) {
                const i = y * W + x, n = seen[i];
                if (n >= RIDGE && n < BARK && s.cover[((Math.floor(y / u) & 63) << 8) + ((Math.floor(x / u) + 2048 - run) & 255)] > limit) out[i] = colors[n + COLORS];
            }
        }
        const low = Math.min(span(T, 3050, 3500), 1 - span(T, 5000, 5450));
        if (low > 0) for (let i = Math.floor(home.y - 21 * u) * W; i < out.length; i += 1) if (s.long[i] && seen[i] >= SNOW && low > dither(i % W, Math.floor(i / W))) out[i] = colors[Math.min(SNOW + 3, seen[i] + 2)];
        for (let n = 0; n < s.wood.at.length; n += 1) {
            const i = s.wood.at[n];
            if (seen[i] < SNOW) out[i] = colors[BARK + clamp(Math.round(s.wood.light[n] + s.wood.side[n] * sun.side), 0, 4)];
        }

        // The crown. A gust bends it before it takes the leaves.
        const wild = 1 + 1.2 * Math.min(span(T, AT.gust - 300, AT.gust), 1 - span(T, AT.lift + 400, AT.land));
        for (const blob of s.blobs) {
            const pull = T > AT.part ? 0 : 7 * u * ease.in(span(T, AT.gust - 140 + ((blob.x - s.cx) / s.half + 1) * 130, AT.gust + 330));
            blob.sx = Math.sin(T / 480 + blob.x / (26 * u) + blob.phase * 0.3) * wild + pull;
            blob.sy = Math.sin(T / 610 + blob.phase) * 0.6;
            blob.age = T - blob.bloom;
            blob.size = blob.age > 0 && T > AT.part ? lerp(0.15, 1, ease.back(span(blob.age, 0, 260))) : 1;
        }
        const put = (x, y, form, color, where) => {
            for (let i = 0; i < form.length; i += 2) {
                const px = x + form[i], py = y + form[i + 1];
                if (px < 0 || px >= W || py < 0 || py >= H) continue;
                const n = py * W + px;
                if (where && bark[n] === 1) continue;
                out[n] = color;
                seen[n] = LEAVES;
            }
        };
        const bloomed = T > AT.part;
        for (const leaf of s.under) {  // The dark inside of the crown, so that no hole shows the night behind it
            const blob = s.blobs[leaf.blob], tone = clamp(Math.round(leaf.light + leaf.side * sun.side) - 1, 0, 5);
            if (bloomed ? blob.age < 110 : T > leaf.fly) continue;
            put(Math.round(blob.x + leaf.dx * blob.size + blob.sx), Math.round(blob.y + leaf.dy * blob.size + blob.sy), BIG[0], s.leafPaint[bloomed ? 0 : hueOf(leaf, blob, T)][tone], 0);
        }
        for (const leaf of s.leaves) {
            const blob = s.blobs[leaf.blob];
            const tone = clamp(Math.round(leaf.light + leaf.side * sun.side), 0, 5);
            if (bloomed) {
                if (blob.age > 0) {
                    const fresh = blob.age + leaf.chance * 60 < 130;
                    if (fresh && blob.size > 0.6 && leaf.chance > 0.55) continue;  // These are larger, so half of them is enough.
                    put(Math.round(blob.x + leaf.dx * blob.size + blob.sx), Math.round(blob.y + leaf.dy * blob.size + blob.sy), fresh ? (blob.size < 0.6 ? SMALL[leaf.form % 3] : BIG[0]) : LEAF[leaf.form], fresh ? s.leafPaint[0][Math.min(5, tone + 2)] : s.leafPaint[0][tone], blob.back ? 1 : 0);
                } else if (T > leaf.bud) put(Math.round(leaf.x), Math.round(leaf.y), T > leaf.bud + 160 ? SMALL[leaf.form % 3] : TINY[0], s.leafPaint[leaf.form ? 0 : 1][3], 0);
                continue;
            }
            const away = T - leaf.fly;
            if (away >= leaf.long) continue;
            const hue = hueOf(leaf, blob, T);
            if (away <= 0) {
                put(Math.round(leaf.x + blob.sx), Math.round(leaf.y + blob.sy), LEAF[leaf.form], s.leafPaint[hue][tone], blob.back ? 1 : 0);
                continue;
            }
            const part = away / leaf.long, at = leaf.from + (1 - leaf.from) * (0.45 * part + 0.55 * smooth(part)), step = Math.round(at * 2048), size = waySize[step];
            const right = wayX[step + 9] - wayX[step], down = wayY[step + 9] - wayY[step], long = Math.sqrt(right * right + down * down) || 1, off = (leaf.off + Math.sin(at * 15 - T / 120 + leaf.chance * 0.6) * 13 * u) * size, join = smooth(Math.min(1, part * 2.4));
            const x = Math.round(lerp(leaf.x + blob.sx, wayX[step] - (down / long) * off, join)), y = Math.round(lerp(leaf.y + blob.sy, wayY[step] + (right / long) * off, join));
            const spin = Math.floor(T / 70 + leaf.chance * 9);
            put(x, y, size > 0.7 ? LEAF[leaf.form > 3 ? 4 : (leaf.form + spin) % 4] : size > 0.36 ? SMALL[spin % 3] : TINY[0], s.leafPaint[hue][clamp(tone + (spin % 3) - 1, 1, 5)], 0);
        }
        // No single cell of wood or sky shows through a full crown.
        if (T < AT.gust || T > AT.tree) for (let y = 1; y < s.base - 60 * s.sy; y += 1) for (let i = y * W + 1; i < (y + 1) * W - 1; i += 1) {
            if (seen[i] !== LEAVES && (seen[i - 1] === LEAVES) + (seen[i + 1] === LEAVES) + (seen[i - W] === LEAVES) + (seen[i + W] === LEAVES) > 2) out[i] = out[seen[i - 1] === LEAVES ? i - 1 : i + 1];
        }
        for (const step of s.prints) if (T > step.t) {
            const [wide, high] = [Math.max(3, Math.round(6 * step.scale * u)), Math.max(1, Math.round(3 * step.scale * u))], left = Math.round(step.x + step.side * 6 * step.scale * u - wide / 2);
            for (let dy = 0; dy <= high; dy += 1) for (let dx = 0; dx < wide; dx += 1) {
                const n = (Math.round(step.y) + dy) * W + left + dx;
                if ((wide > 2 && (dx === 0 || dx === wide - 1) && (dy === 0 || dy === high)) || seen[n] < SNOW || seen[n] >= CLOUD) continue;
                out[n] = colors[SNOW + (dy < high ? 3 : 0)];  // Deep, with a bright edge at the front
            }
        }
        const [own, guest] = [T < AT.lift + 200 ? {...s.spots.home, up: 90 * u * ease.in(span(T, AT.lift, AT.lift + 200))} : T > AT.land && T < AT.gone ? mineAt(s, T) : null, T > AT.come ? theirsAt(s, T) : null];
        for (const [mon, spot] of [[stage.mine, own], [stage.theirs, guest]]) if (spot) {
            if (low > 0 && T > 2590) cast(stage, s, mon, spot, low);
            // The grass under it is a little darker.
            const wide = (mon.w * 0.42 * spot.scale + 2) * (1 - Math.min(1, spot.up / (60 * u) + (spot.down || 0) * 3));
            for (let dy = -3; dy <= 3; dy += 1) for (let dx = -Math.round(wide); dx <= wide; dx += 1) if (Math.hypot(dx / wide, dy / (3.4 * spot.scale)) < 1) { const i = (Math.round(spot.y) + dy) * W + Math.round(spot.x) + dx; if (seen[i] >= RIDGE && seen[i] < BARK) out[i] = colors[seen[i] + COLORS]; }
        }
        g.putImageData(s.data, 0, 0);
        weather(stage, s, T);
        // Blades at the front edge, high in summer, with snow in winter
        const css = (n) => `rgb(${[0, 1, 2].map((c) => Math.round(s.now[n * 3 + c])).join()})`, tones = [css(GRASS + 5), css(GRASS + 4), css(GRASS + 3)], tip = [css(GRASS + 2), css(SNOW + 1)];
        const tall = 1 + 0.35 * summer - Math.min(span(T, 2700, 3350), 1 - ease.out(span(T, 5300, 6000)));
        s.blades.forEach((blade) => {
            const reach = Math.round(blade.tall * tall), bend = blade.lean + Math.sin(T / 560 + blade.x / 23) * 1.6 + 9 * u * hop(span(T, AT.gust - 100, AT.land));
            const frost = T > 2950 + blade.tone * 120 && T < 3900;
            if (reach > 3) for (let n = 0; n < reach; n += 1) stage.dot(blade.x + bend * (n / reach) ** 2, H - n, n > reach * 0.72 ? tip[frost ? 1 : 0] : tones[blade.tone], n < reach * 0.5 ? 2 : 1, 1, front);
        });
    }

    // The moon stands behind them, so their shadows lie on the snow in front of them.
    function cast(stage, s, mon, {x, y, scale, up, turn}, strength) {
        const {W, H, dither} = stage, {out, seen, paint: colors, sun} = s, {w, h, on} = s.shapes.get(mon), half = (w * scale) / 2;
        const long = Math.round(h * scale * 0.5 * Math.min(1, scale + 0.1)), lean = (x - sun.x) / (sun.r * 1.5);
        for (let dy = 0; dy < long; dy += 1) {
            const row = h - 1 - Math.floor((dy / long) * h), py = Math.round(y + 1 + up * 0.5 + dy);
            if (py < H) for (let dx = Math.ceil(-half); dx < half; dx += 1) {
                const at = Math.min(w - 1, Math.floor((dx + half) / scale)), px = Math.round(x + dx + lean * dy), i = py * W + px;
                if (px >= 0 && px < W && on[row * w + (turn && !mon.isBall ? w - 1 - at : at)] && seen[i] >= SNOW && seen[i] < CLOUD && strength > dither(px, py)) out[i] = colors[Math.min(SNOW + 3, seen[i] + 2)];
            }
        }
    }

    // Snow, and petals that fall for ever
    function weather(stage, s, T) {
        const {W, H, g, front, span, lerp, dot} = stage, {u, cx, half, base, sy} = s;
        if (T > 2500 && T < 5800) {
            // Time nearly stands still while the two look at each other.
            const flow = T - 560 * smooth(span(T, AT.meet - 60, AT.part)) + 1.3 * Math.max(0, T - AT.part), last = AT.part - 560;
            for (const [a, b, c, d] of s.flakes) {
                const near = d > 0.82, long = near ? 900 : 1500 + c * 900, at = (flow - 2500) / long - b, turn = Math.floor(at), begun = turn * long + b * long + 2500;
                if (turn < 0 || begun > last) continue;
                const y = (at - turn) * (H + 8) - 4, x = ((a * W + turn * 47 + Math.sin(flow / 420 + c * 6.3) * 5 * u + (at - turn) * 26 * u) % W + W) % W;
                dot(x, y, d < 0.35 ? s.snowDim : '#ffffff', near ? 2 : 1, near ? 2 : 1, near ? front : g);
            }
        }
        const early = T < 2400;
        if (early || T > AT.tree + 200) s.fall.forEach(([a, b, c, d], i) => {
            const long = early ? 1300 + c * 500 : 4200 + c * 2600, at = T / long + b, turn = Math.floor(at), begun = (turn - b) * long;
            if (early ? begun > 640 : begun < AT.tree + 120) return;
            const part = at - turn, from = base - (78 + ((a * 97 + turn * 0.37) % 1) * 60) * sy, to = s.crest(cx) + (4 + d * 44) * u, spot = (a + turn * 0.618) % 1;
            const x = cx + (spot - 0.5) * 2 * half * 0.98 + Math.sin(part * 9 + c * 6.3) * 7 * u + part * 16 * u, y = lerp(from, to, part);
            dot(x, y, s.petal[i % s.petal.length], Math.sin(part * 26 + a * 9) > -0.2 ? 2 : 1, Math.sin(part * 26 + a * 9) > 0.4 ? 1 : 2, d > 0.7 ? front : g);
        });
    }
    // A clear picture of a Pokémon at another size: every pixel gets the middle color of those that it covers.
    // A Poké Ball, which stands for one without a picture, rolls, and is drawn anew for every angle.
    function sized(stage, s, mon, scale, degrees = 0) {
        const {sizes} = s.shapes.get(mon), step = mon.isBall ? (((Math.round(degrees / 15) * 15) % 360) + 360) % 360 : 0, high = Math.max(4, Math.round((mon.art.height * mon.unit * scale) / 2)), key = `${high}/${step}`;
        if (step && !sizes.has(step)) {
            const art = stage.canvas(44, 44);
            stage.context(art).drawImage(TradeShow.drawBall(stage.canvas(11, 11), step), 0, 0, 44, 44);
            sizes.set(step, {...mon, art});
        }
        mon = sizes.get(step) || mon;
        if (scale > 0.985) return mon;
        if (!sizes.has(key)) {
            const wide = Math.max(4, Math.round((high * mon.art.width) / mon.art.height));
            const from = stage.pixels(mon.art), art = stage.canvas(wide, high), g = stage.context(art), to = g.createImageData(wide, high);
            for (let y = 0; y < high; y += 1) for (let x = 0; x < wide; x += 1) {
                const sum = [0, 0, 0];
                let hits = 0;
                for (let n = 0; n < 9; n += 1) {
                    const i = (Math.floor(((y + ((n % 3) + 0.5) / 3) * mon.art.height) / high) * mon.art.width + Math.floor(((x + (Math.floor(n / 3) + 0.5) / 3) * mon.art.width) / wide)) * 4;
                    if (from[i + 3] > 100) { hits += 1; for (let c = 0; c < 3; c += 1) sum[c] += from[i + c]; }
                }
                if (hits > 3) to.data.set([...sum.map((value) => value / hits), 255], (y * wide + x) * 4);
            }
            g.putImageData(to, 0, 0);
            sizes.set(key, {art, unit: 2, isBall: mon.isBall});
        }
        return sizes.get(key);
    }

    // One of the two on the ground. When it lands, it gives way a little.
    function stand(stage, s, mon, spot) {
        const flat = spot.pace > 0 && spot.pace < 0.36 && !spot.up ? 0.07 : spot.pace > 0 && spot.pace < 0.12 ? 0.05 : 0;
        const art = sized(stage, s, mon, spot.scale, spot.roll), y = spot.y - spot.up + (spot.down || 0) * mon.h * spot.scale * 1.2, how = {flip: Boolean(spot.turn) && !mon.isBall, wide: 1 + flat, high: 1 - flat}, px = 2 / stage.cell;
        // The low moon behind it draws a bright line around it, and later, from above, a line on top of it.
        if (spot.scale < 0.8) for (const [dx, dy] of (s.time > 6000 ? [[0, -px]] : [[-px, 0], [px, 0], [0, -px]])) stage.pokemon(art, spot.x + dx, y + dy, {...how, paint: s.rim});
        stage.pokemon(art, spot.x, y, how);
    }

    // What is behind the ridge can't be seen.
    function behindRidge(stage, s) {
        const {fine, cell} = stage;
        fine.globalCompositeOperation = 'destination-out';
        fine.drawImage(s.mask, 0, 0, (s.mask.width * cell) / 2, (s.mask.height * cell) / 2);
        fine.globalCompositeOperation = 'source-over';
    }

    // Leaves or petals that turn around a Pokémon, half of them behind it
    function ring(stage, s, mon, count, colors, place) {
        count *= stage.clamp((mon.w * mon.h) / 3600, 0.3, 1);  // A small one must not get lost in them.
        for (let i = 0; i < count; i += 1) {
            const [a, b, c, d] = s.swirl[i], spot = place(a, b, c, d, i);
            if (!spot) continue;
            const [x, y, behind, size = 3, lies = false] = spot, layer = behind ? stage.g : stage.front, flat = Math.sin(a * 40 + (lies ? 0 : s.time / 60)) > 0;
            stage.dot(x, y, colors[i % colors.length], flat ? size : size - 1, flat ? Math.max(1, size - 1) : size, layer);
        }
    }

    // Blossoms come down from the crown, turn around the new one, and lie in the grass around it.
    function blossoms(stage, s, T) {
        if (T < AT.tree + 60) return;
        const {theirs, home, span, lerp, ease} = stage, {u} = s, open = span(T, AT.stand + 120, AT.stand + 860), spread = ease.out3(open);
        const time = (Math.min(T, AT.stand + 120) + 760 * (open - (open * open) / 2)) / 150;  // They turn slower and slower.
        ring(stage, s, {w: 60, h: 60}, 230, s.petal, (a, b, c, d) => {
            const down = ease.inOut(span(T, AT.tree + 60 + b * 190, AT.tree + 400 + b * 150)), turn = a * 6.3 + time + down * 3;
            if (!down) return null;
            const wide = lerp(theirs.w * 0.5 + (6 + d * 26) * u, Math.min(theirs.w * 0.5, 34 * u) + (8 + d * 62) * u, spread) * lerp(1.5, 1, down);
            const x = home.x + Math.cos(turn) * wide, air = lerp(s.base - (88 + c * 30) * s.sy, home.y - c * theirs.h * 1.05, down) + Math.sin(turn) * wide * 0.22;
            const lands = open > 0.6 + b * 0.4, ground = Math.max(s.crest(x) + 4 * u, home.y + 3 * u + Math.sin(turn) * (5 + d * 13) * u);
            return [x, lands ? ground : lerp(air, ground, (open / (0.6 + b * 0.4)) ** 2) - hop(open) * 12 * u, Math.sin(turn) < 0, open > 0.4 + d * 0.4 ? 2 : 3, lands];
        });
    }

    // The own one from its place at the tree until it lands in the snow
    function leave(stage, s, t) {
        const {mine, home, span, lerp, ease, clamp} = stage, {u, spots} = s;
        if (t < AT.lift) {
            // It is happy in spring, looks over the land in summer, and in autumn the wind pulls at it.
            const joy = hop(span(t, 200, 480)) * 9 * u + hop(span(t, 480, 680)) * 4 * u, pull = ease.in(span(t, AT.gust - 40, AT.lift));
            const flat = t < 200 ? span(t, 80, 200) * 0.08 : t > 680 && t < 780 ? 0.07 : 0;
            stage.pokemon(mine, home.x + pull * 3 * u, home.y - joy - pull * 2 * u, {flip: t > 1000 && t < AT.gust + 120 && !mine.isBall, wide: 1 + flat, high: 1 - flat, degrees: Math.round(pull * 6)});
        } else if (t < AT.land) {
            // Up with the wind, and down like a leaf. It looks back at the tree all the way.
            const up = span(t, AT.lift, AT.peak), down = span(t, AT.peak, AT.land), at = up < 1 ? 0.4 * (0.5 * up + 0.5 * ease.inOut(up)) : 0.4 + 0.6 * (0.5 * down + 0.5 * smooth(down));
            const [x, y] = along(s.flight, at), scale = lerp(1, spots.mine.scale, down), tilt = up < 1 ? 6 + Math.sin(up * 3.1) * 6 : Math.sin(down * 6.3) * -10 * (1 - down);
            const mon = sized(stage, s, mine, scale), high = (mine.h * scale) / 2, edge = (mine.w * scale) / 2 + 2;
            stage.pokemon(mon, clamp(x + 3 * u * (1 - up), edge, stage.W - edge), y + high - 2 * u * (1 - up), {degrees: Math.round(tilt / 3) * 3});
        }
        // Some leaves turn around it. They come down with it, and stay in the snow.
        if (t > AT.gust - 60 && t < 6300) ring(stage, s, mine, 100, s.autumn, (a, b, c, d) => {
            const wide = (mine.w * 0.5 + 6 * u) * (0.75 + d * 0.6);
            if (t < AT.lift) {
                const near = span(t, AT.gust - 60 + b * 80, AT.lift), turn = a * 6.3 + t / 130;
                return near <= 0 ? null : [lerp(home.x - s.half * 0.8, home.x + Math.cos(turn) * wide, ease.out(near)), lerp(home.y - 70 * u * (0.4 + d), home.y - mine.h / 2 + (c - 0.5) * mine.h * 1.15, ease.out(near)) + Math.sin(turn) * wide * 0.3, Math.sin(turn) < 0.35];
            }
            const [x, y] = along(s.flight, 0.4 * Math.min(1, span(t, AT.lift, AT.peak)) + 0.6 * span(t, AT.peak, AT.land)), scale = lerp(1, spots.mine.scale, span(t, AT.peak, AT.land));
            const calm = span(t, AT.peak, AT.land + 160), turn = a * 6.3 + (Math.min(t, AT.peak) + (AT.land + 160 - AT.peak) * (calm - (calm * calm) / 2)) / 130;
            const lie = [spots.mine.x + Math.cos(turn) * wide * 1.15, spots.mine.y + 1 + Math.sin(turn) * 5 * u + (b - 0.3) * 4 * u];
            while (s.bark[Math.round(lie[1]) * stage.W + Math.round(lie[0])]) lie[1] += 1;  // Not on the roots
            const fall = ease.in(span(t, AT.land - 420 + c * 200, AT.land + 40 + c * 180));
            if (fall === 1 && t > s.melt[Math.min(stage.H - 1, Math.round(lie[1])) * stage.W + clamp(Math.round(lie[0]), 0, stage.W - 1)]) return null;  // Grass grows over them.
            const air = [x + Math.cos(turn) * wide * scale - b * 14 * (1 - calm), y + (c - 0.5) * mine.h * scale * 1.15 + Math.sin(turn) * wide * 0.3];
            return [lerp(air[0], lie[0], fall), lerp(air[1], lie[1], fall), Math.sin(turn) < 0.35, fall === 1 ? 2 : 3, fall === 1];
        });
    }

    // Snow flies up where it lands.
    function puff(stage, s, x, y, wide, k) {
        if (k <= 0 || k >= 1) return;
        const {u} = s;
        for (let i = -5; i <= 5; i += 1) if (i) stage.dot(x + Math.sign(i) * wide * 0.4 + i * (1.2 + k * 2.4) * u, y - hop(0.25 + k * 0.75) * (8 - Math.abs(i)) * u, '#ffffff', k < 0.5 ? 3 : 2, k < 0.5 ? 2 : 1, stage.front);
    }

    // The own one from the moment when it stands in the snow, until it is behind the ridge
    function own(stage, s, T) {
        if (T < AT.land || T >= AT.gone) return;
        stand(stage, s, stage.mine, mineAt(s, T));
        if (T > AT.away) behindRidge(stage, s);
    }

    TradeShow.add('seasons', {
        ...SHOW,
        load,

        play(stage, t) {
            const {mine, theirs, span, state: s} = stage;
            s.time = t;
            paint(stage, t);
            if (t > AT.come) {
                const hidden = 1 - span(t, AT.come, AT.come + 200);
                stand(stage, s, theirs, {...theirsAt(s, t), down: hidden});
                if (hidden) behindRidge(stage, s);
            }
            own(stage, s, t);
            puff(stage, s, s.spots.mine.x, s.spots.mine.y, mine.w * s.spots.mine.scale, span(t, AT.land, AT.land + 420));
            leave(stage, s, t);
            blossoms(stage, s, t);
        },

        still(stage) {
            this.rest(stage, 0);
        },

        // It lives on. After a while the own one hops once more and goes over the ridge.
        rest(stage, t) {
            const T = LENGTH + t, s = stage.state;
            s.time = T;
            paint(stage, T);
            own(stage, s, T);
            blossoms(stage, s, T);
        },
    });
})();
