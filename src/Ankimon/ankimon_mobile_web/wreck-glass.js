// The page is a sheet of pixel glass. It cracks while the light gathers, and bursts into
// shards. Some fly past the player, others sink into a starry void behind the page. Then
// they rise out of the void and fit back.
const Glass = (() => {
    'use strict';

    const {ink, clamp, strain, ICE, VOID} = Stage3D;
    const NEAR = 950;   // How long a shard flies at the player before it is out of sight

    // The rim of a jewel is cut twice. Two stripes of light lie across each shard.
    function rim(x, y, depth, lit, {id, jewel, tones: [, mid, bright]}) {
        const stripe = (x + y * 2 + id * 17) % 52;
        if (depth < 1.2) return lit > 0 ? bright : mid;
        if (depth < 2.6 && jewel) return lit > 0 ? ink(bright, 200) : ink(mid, 150);
        return stripe < 8 || (stripe > 13 && stripe < 20) ? ink(bright, 44) : ink(mid, 20);
    }

    function plan({luck}, i, {hit}) {
        const mode = hit.power === 'max' ? (luck[0] < 0.4 ? 'near' : 'sink') : i < 13 ? ['sink', 'near'][i % 2] : 'loose';
        return {mode, still: hit.power === 'less' && i > 23, jewel: hit.jewels, thick: hit.jewels ? 14 : 8};
    }

    function fly({mode, dx, dy, luck: [, a, b, c]}, age) {
        age += 60;  // It starts with a snap.
        const go = 1 - Math.exp(-age / 300);
        const axis = [-dy, dx, 0];
        // It hangs from the page and swings.
        if (mode === 'loose') {
            const swing = 1 - Math.exp(-age / 260) * Math.cos(age / 90);
            const roll = swing * (b - 0.5) * 0.36 + Math.sin(age / 420 + c * 6) * 0.02 * go;
            return {x: dx * 14 * go, y: (10 + dy * 8) * go, z: 30 * go, axis, turn: 0.3 * swing * (a - 0.5), roll, deep: false};
        }
        // It flies past the player.
        const k = age / NEAR;
        if (mode === 'near' && k < 1) {
            const [x, y] = [dx * (90 + 330 * a) * go * (1 + k), 110 * (dy - 1) * go + 812 * k * k];
            return {x, y, z: 600 * k ** 1.2, axis, turn: (0.8 + b * 1.6) * k, roll: (c - 0.5) * 2.4 * k, deep: false};
        }
        // It sinks into the void and drifts there. Some turn over and show their cut back.
        const far = 200 + a * 900;
        return {
            x: dx * (40 + 80 * b) * go + Math.sin(age / 2300 + c * 6) * 14 * go,
            y: (dy * 40 + 10 + c * 50) * go + Math.cos(age / 1900 + a * 6) * 12 * go,
            z: -far * (1 - Math.exp(-age / 650)),
            axis, turn: b < 0.35 ? age / 900 + 3 * go : (0.5 + b * 0.6 + Math.sin(age / 700 + c * 6) * 0.35) * go,
            roll: (c - 0.5) * (1.4 * go + age / 2600),
            fade: (1 - 0.45 * go * far / 1100) * (mode === 'near' ? clamp((k - 1) * 3) : 1), deep: true,
        };
    }

    // Clouds in the void. Light pours through the break and dies away to a glow behind the scene.
    function sky(stage, time) {
        const {w, h, x, y, hit, sky} = stage;
        const [mist, glow] = stage.clouds ||= [new Float32Array(w * h), new Float32Array(w * h)];
        const [warm, cold] = [hit.light, hit.jewels ? ICE : hit.light].map(light => [VOID[1], ...light].map(color => ink(color)));
        const flare = time < 0 ? 3.4 + time / 600 : 1.2 + 3.5 * Math.exp(-time / 380);
        sky.fill((column, row) => (Math.sin(column * 0.024 - row * 0.03) > 0 ? cold : warm), (column, row, i) => {
            // The clouds stay the same, so each cell works them out only once.
            glow[i] ||= Math.exp(-Math.hypot(column - x, row - y) / 70);
            mist[i] ||= 0.001 + 1.7 * clamp(0.12 + 0.42 * (Math.sin(column * 0.045 + Math.sin(row * 0.06) * 1.8)
                + Math.sin(row * 0.075 - column * 0.021 + 2) + Math.sin((column + row) * 0.13 + Math.sin(column * 0.09)) * 0.45));
            return mist[i] + glow[i] * flare;
        });
        sky.stars(time, ink(hit.light[1]));
    }

    return Stage3D.act('glass', {
        less: {pieces: 44}, max: {pieces: 54}, shade: false, rim, plan, fly, sky,
        cut: ({shards, power}) => shards(power.pieces),
        setup(stage) {
            stage.eye = null;   // Each shard is seen straight on.
        },
        strain: (shard, k, time) => ({...strain(shard, k, time), deep: shard.mode === 'sink'}),
    });
})();
