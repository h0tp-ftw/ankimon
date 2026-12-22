// The entrance of a rare Pokémon in a battle replay. The lights go out, a white
// shape gathers light, and a burst reveals it under a banner with its tier. A dim
// glow stays behind it for the rest of the battle.
//
// The light is drawn on a small canvas that is scaled up, so it is in big pixels.
const RareEntrance = (() => {
    'use strict';

    const PIXEL = 4;
    const CHARGE = 1000;   // Milliseconds of gathering light, then of celebration
    const PARTY = 1700;
    const RAYS = 13;
    const NIGHT = [8, 11, 18];
    // Dark, middle and bright light for each tier. The scene goes dark in both themes.
    const LIGHT = {
        Shiny: ['#6b4a00', '#ffb52e', '#fff3b8'],
        Mythical: ['#6a1f5c', '#ff6fb5', '#ffd6ee'],
        Legendary: ['#6b3500', '#ff9a2e', '#ffe58a'],
        Paradox: ['#3d2a86', '#9a7bff', '#ddd0ff'],
        Mega: ['#0b5a4e', '#35d6a8', '#c9fff0'],
        Gmax: ['#7a1230', '#ff4d6d', '#ffc2cc'],
        Ultra: ['#143a86', '#4da3ff', '#cfe8ff'],
        Starter: ['#1f5a22', '#6fd35f', '#dcffc9'],
    };
    // Spreads three colors into soft light without any blending.
    const DITHER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);

    const byId = id => document.getElementById(id);
    const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
    const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
    let show = null;

    // Colors come from the first tier here that the Pokémon has.
    function look(tier, shiny) {
        const tiers = String(tier || '').split(',').map(name => name.trim()).filter(name => LIGHT[name]);
        const main = shiny ? 'Shiny' : Object.keys(LIGHT).find(name => tiers.includes(name)) || 'Legendary';
        return {light: LIGHT[main].map(rgb), bright: LIGHT[main][2], label: [shiny && 'Shiny', ...tiers].filter(Boolean).join(' ') || 'Rare'};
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
        for (let y = 0, i = 0; y < h; y++) {
            for (let x = 0; x < w; x++, i++) {
                far[i] = Math.hypot(x - cx, y - cy);
                turn[i] = Math.atan2(y - cy, x - cx) / (2 * Math.PI) + 1;
            }
        }
        return {w, h, cx, cy, far, turn, reach: Math.hypot(w, h) * 0.62};
    }

    // Sparks fly in while the light gathers and out when it bursts.
    const SPARKS = Array.from({length: 54}, (_, i) => ({
        angle: i * 2.399963, speed: 0.55 + ((i * 37) % 23) / 23, late: ((i * 53) % 29) / 29, big: i % 4 === 0,
    }));

    function draw(time) {
        const {canvas, field, light} = show;
        const {w, h, cx, cy, far, turn, reach} = field;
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
        const strength = burst < 0 ? 0.12 + gather * gather * 0.75
            : 1.15 + Math.max(1 - burst / 170, 0) * 1.7 - settled * 0.82;
        // The dark falls and lifts in steps, by leaving out more and more pixels.
        const night = burst < 0 ? Math.min(time / 260, 1) : 1 - settled;
        const spin = time * (burst < 0 ? 0.0003 + gather * 0.0006 : 0.00035);
        const wave = burst * 0.16;
        // On a light page the glow that stays is pale, or it would look like dirt.
        const pale = settled === 1 && document.documentElement.dataset.theme === 'light';
        const tones = pale ? [light[2], light[2], light[1]] : light;

        for (let i = 0; i < far.length; i++) {
            const x = i % w;
            const grain = DITHER[((i / w | 0) % 4) * 4 + x % 4];
            const ray = (turn[i] * RAYS + spin * RAYS) % 1 < 0.5;
            const fade = Math.max(1 - far[i] / (reach * (burst < 0 ? 0.35 + gather * 0.65 : 1)), 0);
            let level = Math.floor(strength * (ray ? 1 : 0.3) * fade * 2.6 + grain);
            if (burst >= 0 && Math.abs(far[i] - wave) < 1.6 && burst < 900) level = 3;
            const color = level > 0 ? tones[Math.min(level, 3) - 1] : night > grain ? NIGHT : null;
            if (color) [data[i * 4], data[i * 4 + 1], data[i * 4 + 2], data[i * 4 + 3]] = [...color, 255];
        }
        for (const {angle, speed, late, big} of SPARKS) {
            let away;
            let drop = 0;
            if (burst < 0) {
                const trip = (time / 620 + late) % 1;
                if (trip > gather + 0.25) continue;
                away = (1 - trip) * 46 * speed + 5;
            } else {
                const life = burst / (900 + late * 700);
                if (life > 1 || (life > 0.7 && Math.floor(burst / 70) % 2)) continue;
                away = 8 + (1 - (1 - life) ** 2) * 78 * speed;
                drop = life * life * 26;
            }
            const x = cx + Math.cos(angle) * away * 1.25;
            const y = cy + Math.sin(angle) * away * 0.85 + drop;
            set(x, y, light[2]);
            if (big) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) set(x + dx, y + dy, light[1]);
        }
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

    // 24 pictures a second for the entrance and 8 for the glow, like an old console.
    function loop(now) {
        if (!show) return;
        show.frame = requestAnimationFrame(loop);
        const time = now - show.start;
        if (now - show.last < (time > CHARGE + PARTY ? 125 : 41)) return;
        show.last = now;
        draw(Math.max(time, 0));
    }

    function stop() {
        if (!show) return;
        cancelAnimationFrame(show.frame);
        show.timers.forEach(clearTimeout);
        show.scene.classList.remove('rare-charge', 'rare-burst');
        byId('rare-banner').hidden = true;
        show.canvas.getContext('2d').clearRect(0, 0, show.canvas.width, show.canvas.height);
        show = null;
    }

    function begin(tier, shiny, skipped) {
        stop();
        const canvas = byId('rare-light');
        const now = performance.now();
        show = {canvas, scene: canvas.parentElement, field: measure(canvas), timers: [], frame: 0, last: 0, start: now - skipped, ...look(tier, shiny)};
        byId('rare-banner').textContent = show.label;
        byId('rare-banner').style.setProperty('--rare', show.bright);
        if (calm()) draw(CHARGE + PARTY);
        else show.frame = requestAnimationFrame(loop);
    }

    // The glow alone, for a battle that goes on.
    const glow = (tier, shiny) => begin(tier, shiny, CHARGE + PARTY);

    // onReveal runs when the Pokémon can be seen, and onEnd when the battle can start.
    function play({tier, shiny, onReveal, onEnd}) {
        const still = calm();
        begin(tier, shiny, 0);
        const {scene, label} = show;
        const reveal = () => {
            if (!show.revealed) onReveal(label);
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
            byId('rare-banner').hidden = false;
            reveal();
            show.timers.push(setTimeout(end, 1200));
            return;
        }
        scene.classList.add('rare-charge');
        show.timers.push(setTimeout(() => {
            scene.classList.replace('rare-charge', 'rare-burst');
            byId('rare-banner').hidden = false;
            reveal();
        }, CHARGE), setTimeout(end, CHARGE + PARTY));
    }

    // A click on the scene or Escape goes straight to the battle.
    const skip = () => { if (show && show.finish) show.finish(); };

    return {play, glow, stop, skip};
})();
