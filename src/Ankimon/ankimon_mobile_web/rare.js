// The entrance of a rare Pokémon in a battle replay. The lights go out, a white
// shape gathers light, and a burst reveals it under a banner with its tier. A dim
// glow stays behind it for the rest of the battle. Diancie gets jewels instead.
//
// The light is drawn on a small canvas that is scaled up, so it is in big pixels.
const RareEntrance = (() => {
    'use strict';

    const PIXEL = 4;
    const CHARGE = 1000;   // Milliseconds of gathering light, then of celebration
    const PARTY = 1700;
    const RAYS = 13;
    const MORE_RAYS = 31;
    // Safety: light and dark may pass a point at most 3 times a second, or the rays
    // could trigger a seizure. The burst and its rings count too.
    const RAYS_PER_SECOND = 1.1;
    const MORE_RAYS_PER_SECOND = 0.5;
    const NIGHT = [8, 11, 18];
    // Dark, middle and bright light for each tier. The scene goes dark in both themes.
    const LIGHT = {
        Diancie: ['#7a2458', '#ff86c3', '#ffe6f4'],
        Shiny: ['#6b4a00', '#ffb52e', '#fff3b8'],
        Mythical: ['#6a1f5c', '#ff6fb5', '#ffd6ee'],
        Legendary: ['#6b3500', '#ff9a2e', '#ffe58a'],
        Paradox: ['#3d2a86', '#9a7bff', '#ddd0ff'],
        Mega: ['#0b5a4e', '#35d6a8', '#c9fff0'],
        Gmax: ['#7a1230', '#ff4d6d', '#ffc2cc'],
        Ultra: ['#143a86', '#4da3ff', '#cfe8ff'],
        Starter: ['#1f5a22', '#6fd35f', '#dcffc9'],
    };
    const ICE = ['#1f4f73', '#86dcff', '#ecfaff'].map(hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)));
    // Spreads three colors into soft light without any blending.
    const DITHER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);

    const byId = id => document.getElementById(id);
    const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
    const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
    let show = null;

    // `kind` picks the colors. The banner names everything that is special.
    function look({kind, tier, shiny}) {
        const jewels = kind === 'Diancie';
        const tiers = jewels ? [kind] : String(tier || '').split(',').map(name => name.trim()).filter(name => LIGHT[name]);
        const colors = LIGHT[kind] || LIGHT.Legendary;
        return {jewels, light: colors.map(rgb), bright: colors[2], label: [shiny && 'Shiny', ...tiers].filter(Boolean).join(' ') || 'Rare', tiers: tiers.join(' ')};
    }

    // Distance and angle of every pixel from the Pokémon, worked out once.
    function measure(canvas) {
        const scene = canvas.parentElement.getBoundingClientRect();
        const stage = canvas.parentElement.querySelector('.enemy-side .sprite-stage').getBoundingClientRect();
        const w = canvas.width = Math.max(1, Math.ceil(scene.width / PIXEL));
        const h = canvas.height = Math.max(1, Math.ceil(scene.height / PIXEL));
        const cx = stage.width ? (stage.left + stage.width / 2 - scene.left) / PIXEL : w * 0.72;
        const cy = stage.width ? (stage.top + stage.height * 0.52 - scene.top) / PIXEL : h * 0.4;
        const far = new Float32Array(w * h);
        const turn = new Float32Array(w * h);
        const facet = new Float32Array(w * h);  // Distance in the shape of a cut diamond
        for (let y = 0, i = 0; y < h; y++) {
            for (let x = 0; x < w; x++, i++) {
                far[i] = Math.hypot(x - cx, y - cy);
                turn[i] = Math.atan2(y - cy, x - cx) / (2 * Math.PI) + 1;
                facet[i] = Math.abs(x - cx) * 1.3 + Math.abs(y - cy) * (y > cy ? 0.85 : 1.25);
            }
        }
        return {w, h, cx, cy, far, turn, facet, reach: Math.hypot(w, h) * 0.62};
    }

    // Sparks fly in while the light gathers and out when it bursts.
    const SPARKS = Array.from({length: 90}, (_, i) => ({
        angle: i * 2.399963, speed: 0.55 + ((i * 37) % 23) / 23, late: ((i * 53) % 29) / 29, big: i % 4 === 0, gathers: i % 2 === 0,
    }));

    function draw(time) {
        const {canvas, field, light, jewels, lines} = show;
        const {w, h, cx, cy, far, turn, facet, reach} = field;
        const context = canvas.getContext('2d');
        const image = context.createImageData(w, h);
        const data = image.data;
        const set = (x, y, color) => {
            x = Math.round(x);
            y = Math.round(y);
            if (x < 0 || y < 0 || x >= w || y >= h) return;
            const i = (y * w + x) * 4;
            [data[i], data[i + 1], data[i + 2], data[i + 3]] = [...color, 255];
        };
        const burst = time - CHARGE;
        const gather = Math.min(time / CHARGE, 1);
        const settled = Math.min(Math.max(burst - PARTY + 500, 0) / 500, 1);
        // One bright instant at the burst, then full light that settles into the glow.
        const strength = burst < 0 ? 0.12 + gather * 0.55
            : 1.15 + Math.max(1 - burst / 170, 0) * 1.7 - settled * 0.82;
        // The dark falls and lifts in steps, by leaving out more and more pixels.
        const night = burst < 0 ? Math.min(time / 260, 1) : 1 - settled;
        const rays = lines ? MORE_RAYS : RAYS;
        const spin = time * (lines ? MORE_RAYS_PER_SECOND : RAYS_PER_SECOND) / 1000;
        // Rings run outward from the burst.
        const waves = (lines ? [0, 1050] : [0]).map(late => (burst - late) * 0.16).filter(wave => wave >= 0);
        const cut = lines ? 6 : 11;
        const trails = lines && !jewels;  // Diancie has its falling jewels.
        // On a light page the glow that stays is pale, or it would look like dirt.
        const pale = settled === 1 && document.documentElement.dataset.theme === 'light';
        const tones = pale ? [light[2], light[2], light[1]] : light;

        for (let i = 0; i < far.length; i++) {
            const x = i % w;
            const grain = DITHER[((i / w | 0) % 4) * 4 + x % 4];
            // Rays turn. Jewels send out bands of pink and ice in the shape of a diamond.
            const band = jewels ? facet[i] / cut - time / (burst < 0 ? -1200 : 1200) / (lines ? 4 : 1) + 100 : 0;
            const ray = jewels ? band % 1 < 0.55 : (turn[i] * rays + spin) % 1 < 0.5;
            const hues = jewels && !pale && Math.floor(band) % 2 ? ICE : tones;
            const fade = Math.max(1 - far[i] / (reach * (burst < 0 ? 0.35 + gather * 0.65 : 1)), 0);
            let level = Math.floor(strength * (ray ? 1 : 0.3) * fade * 2.6 + grain);
            const away = jewels ? facet[i] : far[i];
            if (burst < 1500 && waves.some(wave => wave < 144 && Math.abs(away - wave) < 1.6)) level = 3;
            // The crystal closes around Diancie before it breaks.
            if (jewels && burst < 0 && Math.abs(facet[i] - (30 + (1 - gather) * 60)) < 1.3) level = 3;
            const color = level > 0 ? hues[Math.min(level, 3) - 1] : night > grain ? NIGHT : null;
            if (color) [data[i * 4], data[i * 4 + 1], data[i * 4 + 2], data[i * 4 + 3]] = [...color, 255];
        }
        for (const {angle, speed, late, big, gathers} of trails ? SPARKS : SPARKS.slice(0, 54)) {
            let away;
            let drop = 0;
            if (burst < 0) {
                // Too many here would flicker, and Diancie has its crystal.
                if (jewels || !gathers) continue;
                const trip = time / CHARGE + late * 0.6 - 0.4;
                if (trip < 0 || trip > 1) continue;
                away = (1 - trip) * 46 * speed + 5;
            } else {
                const life = burst / (900 + late * 700);
                if (life > 1) continue;
                away = 8 + (1 - (1 - life) ** 2) * 78 * speed;
                drop = life * life * 26;
            }
            const x = cx + Math.cos(angle) * away * 1.25;
            const y = cy + Math.sin(angle) * away * 0.85 + drop;
            set(x, y, light[2]);
            // Large sparks shrink before they go out.
            if (big && !(burst > 700 && away > 60 * speed)) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) set(x + dx, y + dy, light[1]);
            // Each spark draws a line behind it.
            if (trails && burst >= 0) for (let tail = 1; tail < 5; tail++) set(x - Math.cos(angle) * tail * 1.25, y - Math.sin(angle) * tail * 0.85, light[tail < 3 ? 2 : 1]);
        }
        if (jewels && burst >= 0) rain(set, w, h, burst, settled, light);
        // Once it has settled, a few stars twinkle in the glow.
        if (burst > PARTY) {
            for (let k = 0; k < 5; k++) {
                const beat = time / 700 + k * 0.37;
                const seed = Math.floor(beat) * 7 + k * 13;
                if (beat % 1 > 0.55) continue;
                const x = cx + Math.cos(seed) * (12 + seed % 22);
                const y = cy + Math.sin(seed * 1.7) * (8 + seed % 13);
                set(x, y, light[2]);
                if (beat % 1 > 0.15 && beat % 1 < 0.4) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) set(x + dx, y + dy, light[1]);
            }
        }
        context.putImageData(image, 0, 0);
    }

    // Cut jewels fall across the whole scene, then only a few.
    function rain(set, w, h, burst, settled, light) {
        for (let k = 0; k < (settled === 1 ? 7 : 26); k++) {
            const pace = 0.022 + (k * 31 % 17) / 900;
            const y = (burst * pace + k * 47) % (h + 14) - 7;
            if (burst * pace < 1 || (settled < 1 && burst * pace + k * 47 < 0)) continue;
            const x = (k * 71 + 13) % w + Math.sin(burst / 500 + k) * 2;
            const [dark, middle, bright] = k % 3 ? light : ICE;
            const size = k % 4 ? 2 : 3;
            for (let dy = -size; dy <= size; dy++) {
                const half = size - Math.abs(dy);
                for (let dx = -half; dx <= half; dx++) set(x + dx, y + dy, dx + dy < -1 ? bright : dx > 0 && dy > 0 ? dark : middle);
            }
        }
    }

    // 24 pictures a second for the entrance and 8 for the glow, like an old console.
    function loop(now) {
        if (!show) return;
        show.frame = requestAnimationFrame(loop);
        const time = now - show.start;
        if (now - show.last < (time > CHARGE + PARTY ? 125 : 41)) return;
        show.last = now;
        draw(Math.max(time, 0));
    }

    function halt() {
        if (!show) return;
        cancelAnimationFrame(show.frame);
        show.resized.disconnect();
        show.timers.forEach(clearTimeout);
        show.scene.classList.remove('rare-charge', 'rare-burst');
        byId('rare-banner').hidden = true;
        show.canvas.getContext('2d').clearRect(0, 0, show.canvas.width, show.canvas.height);
        show = null;
    }

    function begin(pokemon, skipped) {
        halt();
        const canvas = byId('rare-light');
        const now = performance.now();
        show = {canvas, scene: canvas.parentElement, field: measure(canvas), timers: [], frame: 0, last: 0, start: now - skipped, lines: pokemon.lines, ...look(pokemon)};
        // Keep the pixels square, and the light behind the Pokémon, in any window.
        show.resized = new ResizeObserver(() => {
            if (!show) return;
            show.field = measure(canvas);
            if (calm()) draw(CHARGE + PARTY);
        });
        show.resized.observe(canvas.parentElement);
        byId('rare-banner').textContent = show.label;
        byId('rare-banner').style.setProperty('--rare', show.bright);
        if (calm()) draw(CHARGE + PARTY);
        else show.frame = requestAnimationFrame(loop);
    }

    // The glow alone, for a battle that goes on.
    const glow = pokemon => begin(pokemon, CHARGE + PARTY);

    // onReveal runs when the Pokémon can be seen, and onEnd when the battle can start.
    // `blast` is how hard the burst hits the rest of the page: "", "less" or "max".
    // `turn` counts the entrances, so that each looks different from the last.
    function play({onReveal, onEnd, blast, turn, ...pokemon}) {
        Wreck.clear();
        const still = calm();
        begin(pokemon, 0);
        const {scene, tiers} = show;
        const reveal = () => {
            if (!show.revealed) onReveal(tiers);  // Gold already says that it is shiny.
            show.revealed = true;
        };
        const end = () => {
            reveal();
            show.timers.forEach(clearTimeout);
            show.finish = null;
            show.start = Math.min(show.start, performance.now() - CHARGE - PARTY);
            scene.classList.remove('rare-charge', 'rare-burst');
            byId('rare-banner').hidden = true;
            onEnd();
        };
        show.finish = end;
        if (still) {
            scene.classList.add('rare-burst');
            byId('rare-banner').hidden = false;
            reveal();
            show.timers.push(setTimeout(end, 1200));
            return;
        }
        scene.classList.add('rare-charge');
        const hit = () => {
            const {left, top} = scene.getBoundingClientRect();
            return {power: blast, turn, kind: pokemon.kind, jewels: show.jewels, light: (LIGHT[pokemon.kind] || LIGHT.Legendary), x: left + show.field.cx * PIXEL, y: top + show.field.cy * PIXEL};
        };
        // The entrance goes on even if the page cannot be blown apart.
        const wreck = (part, ...how) => {
            try {
                if (blast) Wreck[part](hit(), ...how);
            } catch (error) {
                console.error(error);
                Wreck.clear();
            }
        };
        wreck('charge', CHARGE);
        show.timers.push(setTimeout(() => {
            wreck('blast');
            scene.classList.replace('rare-charge', 'rare-burst');
            byId('rare-banner').hidden = false;
            reveal();
        }, CHARGE), setTimeout(end, CHARGE + PARTY));
    }

    // A click on the scene or Escape goes straight to the battle, with the page whole.
    const skip = () => {
        Wreck.clear();
        if (show && show.finish) show.finish();
    };

    const stop = () => {
        Wreck.clear();
        halt();
    };

    return {play, glow, stop, skip};
})();
