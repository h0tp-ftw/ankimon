// The sky: the player's Poké Ball flies up and passes that of the partner between the clouds,
// which lands and opens. It is night in dark mode and day in light mode.
(() => {
    'use strict';

    const CLOUDS = [['....####....', '..########..', '.##########.', '############'], ['...###..', '.######.', '########']];
    const NIGHT = {sky: ['#070b1f', '#0c1433', '#132050', '#1e3270', '#2f4a8c'], far: '#1a2b57', near: '#10264a', grass: ['#1d5a57', '#17444c', '#0f2f3d'], cloud: '#1d2d60', shine: '#dfe9ff'};
    const DAY = {sky: ['#3f8fe0', '#5ba6ec', '#82c0f4', '#aedaf9', '#d8effc'], far: '#8dbfdd', near: '#6fb893', grass: ['#93d36f', '#6cb75c', '#4f9e52'], cloud: '#ffffff', shine: '#ffffff'};
    // When each part begins, in milliseconds
    const [RISE, PASS, FALL, LAND, OPEN] = [500, 1400, 2500, 3300, 3900];

    TradeShow.add('sky', {
        title: 'Sky',
        cell: 4,
        length: 4500,
        rate: 60,

        // The whole way up, painted once: three windows high, with the ground at the foot
        load(stage) {
            const {W, H, home, light, random, state} = stage;
            const colors = state.colors = light ? DAY : NIGHT;
            const tall = H * 3, horizon = tall - H + home.y - Math.round(H * 0.09);
            const world = state.world = stage.sky(colors.sky.map((color, i) => [i / (colors.sky.length - 1), color]), tall), pen = stage.context(world);
            if (!light) for (let i = 0; i < W * 1.6; i += 1) {
                const [x, y] = [Math.floor(random() * W), Math.floor(random() ** 1.5 * horizon * 0.95)];
                pen.fillStyle = i % 5 ? '#7f8fc4' : '#eef2ff';
                pen.fillRect(x, y, 1, 1);
                if (i % 23 === 0) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) pen.fillRect(x + dx, y + dy, 1, 1);
            }
            pen.fillStyle = colors.cloud;
            for (let i = 0; i < 15; i += 1) {
                const [left, top] = [Math.floor(random() * (W + 10)) - 10, Math.floor(H * 0.35 + (i / 15) * H * 2)];
                CLOUDS[i % 2].forEach((row, y) => [...row].forEach((mark, x) => { if (mark === '#') pen.fillRect(left + x * 2, top + y * 2, 2, 2); }));
            }
            const hills = (color, height, length, salt) => {
                pen.fillStyle = color;
                for (let x = 0; x < W; x += 1) {
                    const up = Math.round((height * (1.2 + Math.sin(x / length + salt) + 0.5 * Math.sin(x / (length * 0.43) + salt * 2))) / 2);
                    pen.fillRect(x, horizon - up, 1, up + 1);
                }
            };
            hills(colors.far, H * 0.13, 21, 1);
            hills(colors.near, H * 0.07, 13, 4);
            pen.drawImage(stage.sky(colors.grass.map((color, i) => [i / 2, color]), tall - horizon), 0, horizon);
        },

        play(stage, t) {
            const {W, H, home, ease, span, lerp, g, state} = stage;
            const {world, colors} = state;
            const lying = home.y - 5;
            // The camera goes up with the first ball, and down with the second one.
            const up = ease.inOut(span(t, RISE, PASS + 300)) - ease.inOut(span(t, FALL - 200, LAND - 100));
            g.drawImage(world, 0, -(H * 2) + Math.round(up * H * 2));

            // Where each ball is at a time, so that its trail is where it was a moment ago
            const mine = (at) => (at < PASS
                ? [W / 2 - ease.inOut(span(at, RISE, PASS)) * W * 0.24, lerp(lying, H * 0.66, ease.inOut(span(at, RISE, PASS)))]
                : [W * (0.26 + span(at, PASS, FALL) * 0.86), H * (0.66 - span(at, PASS, FALL) * 0.5)]);
            const theirs = (at) => (at < FALL
                ? [W * (1.1 - span(at, PASS, FALL) * 0.6), H * (0.1 + span(at, PASS, FALL) * 0.16)]
                : [W / 2, lerp(H * 0.26, lying, ease.in(span(at, FALL, LAND)))]);
            const fly = (path, from, way) => {
                for (let i = 9; i > 0; i -= 1) {
                    const at = Math.floor(t / 42) * 42 - i * 42;
                    if (at < from) continue;
                    const [x, y] = path(at);
                    g.globalAlpha = i < 4 ? 0.8 : i < 7 ? 0.45 : 0.2;
                    stage.dot(x - 1, y - 1, colors.shine, i < 5 ? 3 : i < 8 ? 2 : 1);
                }
                g.globalAlpha = 1;
                stage.ball(...path(t), {degrees: way * t * 0.8});
            };

            if (t < RISE) {  // It hops, and off it goes.
                stage.ball(W / 2, lying - Math.abs(Math.sin((t / RISE) * Math.PI)) * 6);
            } else if (t < PASS) {
                fly(mine, RISE, 1);
            } else if (t < FALL) {
                // Each on its own way, one a little higher, and light where they meet
                fly(mine, RISE, 1);
                fly(theirs, PASS, -1);
                const near = 1 - Math.abs(span(t, PASS, FALL) - 0.52) / 0.16;
                if (near > 0) for (let i = 0; i < 12; i += 1) {
                    const far = 4 + (1 - near) * 16 + (i % 3) * 4, angle = (i / 12) * Math.PI * 2;
                    stage.dot(W * 0.75 + Math.cos(angle) * far, H * 0.3 + Math.sin(angle) * far, colors.shine, i % 3 ? 1 : 2);
                }
            } else if (t < LAND) {
                fly(theirs, PASS, 1);
            } else if (t < OPEN) {
                const part = span(t, LAND, OPEN);
                stage.ball(W / 2, lying - Math.abs(Math.sin(part * Math.PI * 2)) * 9 * (1 - part));
            } else {  // Light goes out from the ball, and there it is.
                const part = span(t, OPEN, OPEN + 420);
                if (part < 1) for (let i = 0; i < 16; i += 1) {
                    const angle = (i / 16) * Math.PI * 2;
                    for (let far = 6 + part * 26; far < 14 + part * 40; far += 2) stage.dot(W / 2 + Math.cos(angle) * far, home.y - 14 + Math.sin(angle) * far, colors.shine, i % 2 ? 1 : 2);
                }
                stage.pokemon(stage.theirs, home.x, home.y, {scale: 0.2 + (stage.theirs.isBall ? 0.3 : 0.8) * ease.out(part), paint: part < 0.7 ? 'white' : ''});
            }
        },

        still(stage) {
            stage.g.drawImage(stage.state.world, 0, -stage.H * 2);
        },
    });
})();
