// Draws the trainer card that Profile exports as a picture. It is a drawing and
// not a screenshot, so it looks the same whatever the size of the window.

(function () {
    'use strict';

    const WIDTH = 960;
    const HEIGHT = 600;
    const SCALE = 2;  // The picture is 1920 × 1200.
    const LEFT = 64;
    const RIGHT = WIDTH - LEFT;

    function load(src) {
        return new Promise(resolve => {
            if (!src) { resolve(null); return; }
            const image = new Image();
            image.onload = () => resolve(image);
            image.onerror = () => resolve(null);  // Draw the card without it.
            image.src = src;
        });
    }

    // Sprites have empty space around them. Without it they can stand on a line.
    function trim(image) {
        const canvas = document.createElement('canvas');
        const [width, height] = [canvas.width, canvas.height] = [image.naturalWidth, image.naturalHeight];
        const pen = canvas.getContext('2d', {willReadFrequently: true});
        pen.drawImage(image, 0, 0);
        const {data} = pen.getImageData(0, 0, width, height);
        let [left, top, right, bottom] = [width, height, -1, -1];
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
            if (data[(y * width + x) * 4 + 3] < 16) continue;
            left = Math.min(left, x);
            right = Math.max(right, x);
            top = Math.min(top, y);
            bottom = Math.max(bottom, y);
        }
        return right < 0 ? null : {image, x: left, y: top, width: right - left + 1, height: bottom - top + 1};
    }

    // `card` has {name, league, level, xp, percent, stats: [[value, label]],
    // trainer, partner, team: [{name, shiny, gift, note, src}], badges: [src], badgeCount}.
    // `images` has a data URL for each picture path on the card.
    window.drawTrainerCard = async function (card, images) {
        const style = getComputedStyle(document.body);
        const color = name => style.getPropertyValue(`--${name}`).trim();
        const canvas = document.createElement('canvas');
        canvas.width = WIDTH * SCALE;
        canvas.height = HEIGHT * SCALE;
        const pen = canvas.getContext('2d');
        pen.scale(SCALE, SCALE);

        const [trainer, partner, team, badges] = await Promise.all([
            load(images[card.trainer]),
            load(images[card.partner]),
            Promise.all(card.team.map(pokemon => load(images[pokemon.src]))),
            Promise.all(card.badges.map(src => load(images[src]))),
            ...[600, 700].map(weight => document.fonts.load(`${weight} 20px "Pixel UI"`)),
        ]);

        // Shrinks to fit, then cuts, so that a long name never runs into anything.
        function text(value, x, y, {size, weight = 500, fill = 'text-bright', align = 'left', max = Infinity, least = size * 0.7}) {
            let shown = String(value).replace(/\s+/g, ' ').trim();
            const font = () => { pen.font = `${weight} ${size}px "Pixel UI", sans-serif`; };
            for (font(); pen.measureText(shown).width > max && size > least; font()) size -= 0.5;
            while (pen.measureText(shown).width > max && shown.length > 2) shown = shown.replace(/.…?$/u, '…');
            pen.fillStyle = color(fill);
            pen.textAlign = align;
            pen.fillText(shown, x, y);
        }
        // A box that loses `step` twice from each corner, like px-box.
        function box(x, y, width, height, step, fill) {
            pen.fillStyle = color(fill);
            pen.fillRect(x + 2 * step, y, width - 4 * step, height);
            pen.fillRect(x + step, y + step, width - 2 * step, height - 2 * step);
            pen.fillRect(x, y + 2 * step, width, height - 4 * step);
        }
        // Like px-meter on the page, with a step at both ends
        function meter(x, y, width, height, step, percent) {
            pen.save();
            pen.beginPath();
            pen.rect(x + step, y, width - 2 * step, height);
            pen.rect(x, y + step, width, height - 2 * step);
            pen.clip();
            pen.fillStyle = color('line');
            pen.fillRect(x, y, width, height);
            pen.fillStyle = color('accent-blue');
            pen.fillRect(x, y, Math.round(width * percent / 100), height);
            pen.restore();
        }
        // Stands a sprite on a line. It grows in whole pixels of the picture, to
        // stay crisp, and shrinks smoothly if it is too large.
        function stand(image, center, floor, {width, height, most, right = null}) {
            const part = image && trim(image);
            if (!part) return null;
            const fit = Math.min(width / part.width, height / part.height, most);
            const zoom = fit < 1 ? fit : Math.floor(fit * SCALE) / SCALE;
            const [w, h] = [part.width * zoom, part.height * zoom];
            const x = Math.round(right === null ? center - w / 2 : right - w);
            pen.imageSmoothingEnabled = fit < 1;
            pen.imageSmoothingQuality = 'high';
            pen.drawImage(part.image, part.x, part.y, part.width, part.height, x, floor - h, w, h);
            return {left: x, width: w};
        }

        pen.fillStyle = color('bg-dark');
        pen.fillRect(0, 0, WIDTH, HEIGHT);
        box(20, 20, WIDTH - 40, HEIGHT - 40, 8, 'line-hover');
        box(26, 26, WIDTH - 52, HEIGHT - 52, 8, 'bg-card');

        // Who it is
        text(card.name, LEFT, 104, {size: 46, weight: 700, max: 430});
        text(card.league, LEFT, 132, {size: 18, fill: 'text-muted', max: 430});
        text(card.level, LEFT, 178, {size: 21, weight: 600});
        text(card.xp, LEFT + 430, 178, {size: 16, fill: 'text-muted', align: 'right'});
        meter(LEFT, 190, 430, 12, 3, card.percent);
        const cols = card.stats.length > 6 ? 4 : 3;
        const step = cols === 4 ? 109 : 148;
        const maxWidth = cols === 4 ? 101 : 138;
        const valueSize = cols === 4 ? 22 : 25;
        const labelSize = cols === 4 ? 13.5 : 15;
        card.stats.forEach(([value, label], index) => {
            const [x, y] = [LEFT + (index % cols) * step, 246 + Math.floor(index / cols) * 58];
            text(value, x, y, {size: valueSize, weight: 600, max: maxWidth});
            text(label, x, y + 20, {size: labelSize, fill: 'text-muted', max: maxWidth});
        });

        // The trainer, and their main Pokémon in the space that is left beside them
        text('github.com/h0tp-ftw/ankimon', RIGHT, 57, {size: 15, weight: 600, fill: 'text-muted', align: 'right'});
        const you = stand(trainer, 770, 336, {width: 250, height: 270, most: 4});
        const [from, to] = [LEFT + 446, (you?.left ?? 700) - 8];
        stand(partner, 0, 336, {width: Math.min(160, to - from), height: 140, most: 2, right: to});

        // Team
        text('Team', LEFT, 366, {size: 16, weight: 600, fill: 'value'});
        if (!card.team.length) text('No team yet', LEFT, 436, {size: 18, fill: 'text-muted'});
        card.team.forEach((pokemon, index) => {
            const center = LEFT + 69 + index * 138.6;
            stand(team[index], center, 474, {width: 134, height: 100, most: 1});
            // As in px-shiny and px-gift
            const look = pokemon.gift ? {weight: 700, fill: 'gift'} : pokemon.shiny ? {weight: 700, fill: 'shiny'} : {weight: 600};
            const name = more => text(pokemon.name, center, 494, {size: 16, ...look, ...more, align: 'center', max: 130, least: 12});
            name();
            if (pokemon.shiny && pokemon.gift) {  // Half of it is gold, as without animations
                pen.save();
                pen.beginPath();
                for (const [x, y] of [[-69, 476], [3, 476], [-3, 502], [-69, 502]]) pen.lineTo(center + x, y);
                pen.clip();
                name({fill: 'gift-gold'});
                pen.restore();
            }
            text(pokemon.note, center, 511, {size: 13.5, fill: 'text-muted', align: 'center'});
        });

        // Earned badges. More of them make each one smaller.
        text(card.badgeCount, LEFT, 547, {size: 16, weight: 600, fill: 'value'});
        const room = RIGHT - LEFT - 150;
        const size = Math.min(32, room / Math.max(1, badges.length) - 2);
        pen.imageSmoothingEnabled = true;
        pen.imageSmoothingQuality = 'high';
        badges.filter(Boolean).forEach((badge, index) => {
            pen.drawImage(badge, LEFT + 150 + index * (size + 2), 541 - size / 2, size, size);
        });
        return canvas;
    };
})();
