// The clock at the foot of the sidebar, because some Pokémon only evolve at a certain
// time: a disc in pixel art, one part day and the other night, that turns behind the
// hills once a day. What is under the arrow at the top is now, and what comes next is on
// the left.
//
//   pixelSky(canvas, {period, time, sunrise, sunset}, width)
//
// `period`, `time` ("21:43") and the hours of `sunrise` and `sunset` come from the clock
// that decides evolutions.
(() => {
    'use strict';

    const SIZE = 2;  // A pixel of the picture is two of the page, like the lines and steps.
    const ARROW = [7, 7, 5, 5, 3, 1];  // The widths of its rows
    const DISC = {  // From the edge to the middle
        day: ['#2c78cf', '#4796e3', '#74b9f2'],
        evening: ['#70406f', '#c3605f', '#f0a262'],
        dawn: ['#5a5aa8', '#c07fa8', '#f3b9a0'],
        night: ['#0a1030', '#121b47', '#1e2e69'],
    };
    const LAND = {
        day: { hills: '#4d9c6b', ground: '#1d5638' },
        evening: { hills: '#6a3d5c', ground: '#33213f' },
        night: { hills: '#1a2a52', ground: '#0c1530' },
    };
    const DITHER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];  // 4 by 4
    const CLOUD = ['..###...', '.######.', '########'];
    const METEOR = ['#ffffff', '#dfe6ff', '#aebcf0', '#8797d8', '#6474b8', '#4a5a9c', '#3a4a88'];
    const REST = 2000;  // One slow step, as for everything that moves beside text

    const skies = new Map();  // What each canvas shows
    // The same "random" numbers every time, so that no star jumps
    const chance = (i, salt) => {
        const value = Math.sin(i * 127.1 + salt * 311.7) * 43758.5453;
        return value - Math.floor(value);
    };
    const hour = (value) => ((value % 24) + 24) % 24;
    const now = ({ time }) => {
        const [hours, minutes] = time.split(':').map(Number);
        return hours + minutes / 60;
    };

    // The evening is the last hour before the night, as in friendship_evolution.py, also
    // where the hours in Settings leave no day. The dawn is only there to look at.
    function partAt(time, { sunrise, sunset }) {
        const at = hour(time);
        if (hour(at - (sunset - 1)) < 1) return 'evening';
        if (at < sunrise || at >= sunset) return 'night';
        return at < sunrise + Math.min(0.9, (sunset - sunrise) / 4) ? 'dawn' : 'day';
    }

    function paint(canvas) {
        const { clock, step, flash } = skies.get(canvas);
        const pen = canvas.getContext('2d');
        const { width, height } = canvas;
        const radius = width / 2;
        const horizon = height - 21;  // The words stand on the ground.
        const small = radius < 45;    // In a low window
        const time = now(clock);
        const inside = (x, y) => y < height && Math.hypot(x + 0.5 - radius, height - y - 0.5) <= radius;
        const dither = (x, y) => (DITHER[(y & 3) * 4 + (x & 3)] + 0.5) / 16 - 0.5;
        const dot = (x, y, color) => {
            if (!inside(x, y)) return;
            pen.fillStyle = color;
            pen.fillRect(x, y, 1, 1);
        };
        // Where an hour is on the disc, `far` of its radius from the middle
        const place = (at, far) => {
            const turn = ((time - at) / 12) * Math.PI;
            return [radius + Math.sin(turn) * far * radius, height - Math.cos(turn) * far * radius].map(Math.round);
        };
        pen.clearRect(0, 0, width, height);

        for (let y = 0; y < horizon + 4; y += 1) {
            for (let x = 0; x < width; x += 1) {
                const [across, up] = [x + 0.5 - radius, height - y - 0.5];
                const at = time - (Math.atan2(across, up) / Math.PI) * 12;
                const colors = DISC[partAt(at + dither(x, y) * 0.9, clock)];
                const depth = (1 - Math.hypot(across, up) / radius) * 2.4 + dither(x, y) + 0.3;
                dot(x, y, colors[Math.max(0, Math.min(2, Math.floor(depth)))]);
            }
        }

        const day = Math.max(0, clock.sunset - clock.sunrise);
        const night = 24 - day;
        const dusk = day ? clock.sunset : 12;
        for (let i = 0; i < 46; i += 1) {
            const edge = Math.min(0.5, night / 6);
            const at = dusk + edge + chance(i, 1) * (night - 2 * edge);
            // As close together in a short night as in a long one
            if (partAt(at, clock) !== 'night' || i > 4 * night) continue;
            const [x, y] = place(at, 0.3 + chance(i, 2) * 0.62);
            const dim = (i + step) % 9 === 0;
            dot(x, y, dim ? '#7f8fc4' : '#eef2ff');
            if (i % 9 === 0 && !dim) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) dot(x + dx, y + dy, '#8fa0d8');
        }
        if (flash) {
            const [x, y] = [Math.round(radius * 0.62 + flash * 3), 9 + flash];
            METEOR.forEach((color, i) => dot(x - i, y - Math.floor(i / 3), color));
        }

        const far = small ? 0.8 : 0.66;  // The hills must not hide them at their highest.
        const size = small ? 0.85 : 1;
        const each = (at, draw) => {
            const [left, top] = place(at, far);
            for (let y = -8; y <= 8; y += 1) for (let x = -8; x <= 8; x += 1) draw(x / size, y / size, left + x, top + y);
        };
        if (day) {
            const noon = clock.sunrise + day / 2;
            for (const [at, away] of [[-0.28, 0.62], [0.26, 0.74], [0.16, 0.42]]) {
                const [x, y] = place(noon + at * day, away);
                CLOUD.forEach((row, j) => [...row].forEach((mark, i) => { if (mark === '#') dot(x - 4 + i, y - 1 + j, '#f4fbff'); }));
            }
            each(noon, (x, y, left, top) => {
                const away = Math.hypot(x, y);
                if (away <= 5.4) dot(left, top, away <= 3.2 ? '#fff7cf' : '#ffe07a');
                else if (away <= 6.8 && (left + top) % 2 === 0) dot(left, top, '#ffe9a6');
            });
        }
        each(dusk + night / 2, (x, y, left, top) => {
            const away = Math.hypot(x, y);
            if (away <= 6.3 && Math.hypot(x - 3.4, y + 1.6) > 5.4) dot(left, top, away > 5.2 && x < -2 ? '#cfd3c2' : '#f7f3d7');
        });

        // The land stays where it is, in the light of now.
        const { hills, ground } = LAND[clock.period];
        const rise = (x, a, b, c) => Math.round(Math.sin(x / a + c) * b + Math.sin(x / (a * 0.43) + c * 2) * b * 0.4);
        for (let x = 0; x < width; x += 1) {
            const [back, front] = [horizon - (small ? 0 : 3) - rise(x, 11, small ? 1 : 2.4, 1.2), horizon + 1 - rise(x, 17, 1.4, 0.4)];
            for (let y = Math.min(back, front); y < height; y += 1) if (y >= back || y >= front) dot(x, y, y >= front ? ground : hills);
        }

        const style = getComputedStyle(canvas);
        pen.fillStyle = style.color;
        for (let y = 0; y < height; y += 1) {
            for (let x = 0; x < width; x += 1) {
                if (inside(x, y) && !(inside(x - 1, y) && inside(x + 1, y) && inside(x, y - 1))) pen.fillRect(x, y, 1, 1);
            }
        }
        pen.fillStyle = style.getPropertyValue('--cursor');
        ARROW.forEach((wide, y) => pen.fillRect(radius - (wide >> 1), y + 1, wide, 1));
    }

    const calm = matchMedia('(prefers-reduced-motion: reduce)');
    const isStill = () => calm.matches || document.body.classList.contains('still');
    setInterval(() => {
        if (document.hidden || isStill()) return;
        for (const [canvas, sky] of skies) {
            if (!canvas.isConnected || !canvas.offsetWidth) continue;
            sky.step += 1;
            paint(canvas);
            // A shooting star, now and then, when there is only night to be seen
            const dark = [-5, 0, 5].every((away) => partAt(now(sky.clock) + away, sky.clock) === 'night');
            if (!dark || sky.step % 20 !== 6) continue;
            const fly = setInterval(() => {
                sky.flash = isStill() ? 0 : (sky.flash + 1) % 14;
                paint(canvas);
                if (!sky.flash) clearInterval(fly);
            }, 60);
        }
    }, REST);

    window.pixelSky = (canvas, clock, width) => {
        const across = 2 * Math.floor(width / SIZE / 2);
        // The arrow stands a little above the disc.
        if (canvas.width !== across) Object.assign(canvas, { width: across, height: across / 2 + ARROW.length - 1 });
        canvas.style.width = `${across * SIZE}px`;
        // The same object, because a shooting star can be on its way
        skies.set(canvas, Object.assign(skies.get(canvas) || { step: 0, flash: 0 }, { clock }));
        paint(canvas);
    };
})();
