// The chart of the six stats from the games, drawn into a `px-chart`:
//
//   pixelChart(place, {width, height, max, label, stats, total})
//
// `stats` go clockwise from the top: {name, value, mark, tip}. A value of null is
// unknown. With every value unknown, only the names are there. `mark` is `best`, or `up`
// or `down` for an arrow beside the value. `max` reaches the outer line, `label` is for
// screen readers, and `total` is optional.
//
// The words keep their size, so draw it again when the place gets another one.
(function () {
    'use strict';

    const ARROWS = {
        up: 'M4 0h2v2h2v2h2v2H0V4h2V2h2z',
        down: 'M0 0h10v2H8v2H6v2H4V4H2V2H0z',
    };

    function draw(tag, attributes, ...children) {
        const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
        for (const [key, value] of Object.entries(attributes)) {
            if (value !== undefined) node.setAttribute(key, value);
        }
        node.append(...children);
        return node;
    }

    window.pixelChart = function (place, { width, height, max, label, stats, total }) {
        const [cx, cy] = [Math.round(width / 2), Math.round(height / 2)];
        // Room for a line above and below, and for the longest name at the sides
        const radius = Math.floor(Math.min(cy - 22, (cx - 60) / 0.866));
        const corner = (i, share) => {
            const angle = ((i * 60 - 90) * Math.PI) / 180;
            return [cx + radius * share * Math.cos(angle), cy + radius * share * Math.sin(angle)].map(Math.round);
        };
        const outline = (shares) => shares.map((share, i) => corner(i, share).join()).join(' ');

        const svg = draw('svg', { width, height, role: 'img', 'aria-label': label });
        for (const share of [0.25, 0.5, 0.75, 1]) {
            svg.append(draw('polygon', { class: 'ring', points: outline(stats.map(() => share)) }));
        }
        stats.forEach((_, i) => {
            const [x2, y2] = corner(i, 1);
            svg.append(draw('line', { class: 'ring', x1: cx, y1: cy, x2, y2 }));
        });
        if (stats.some(({ value }) => value !== null)) {
            const shares = stats.map(({ value }) => Math.max(0, Math.min(1, (value || 0) / max)));
            svg.append(draw('polygon', { class: 'shape', points: outline(shares) }));
            shares.forEach((share, i) => {
                const [x, y] = corner(i, share);
                svg.append(draw('rect', { x: x - 3, y: y - 3, width: 6, height: 6 }));
            });
        }

        const marked = [];
        stats.forEach(({ name, value, mark, tip }, i) => {
            const [x, y] = corner(i, 1);
            const middle = i % 3 === 0;  // At the top and at the bottom, name and value are on one line.
            const side = i < 3 ? x + 9 : x - 9;
            const number = value !== null && draw('tspan', {
                class: `value${mark ? ` ${mark}` : ''}`, ...(middle ? {} : { x: side, dy: 17 }),
            }, String(value));
            const text = draw('text', middle
                ? { x: cx, y: i ? y + 17 : y - 8, 'text-anchor': 'middle', 'data-tip': tip }
                : { x: side, y: y + (number ? -3 : 4), 'text-anchor': i < 3 ? 'start' : 'end', 'data-tip': tip },
            middle ? `${name} ` : name, ...(number ? [number] : []));
            svg.append(text);
            if (ARROWS[mark]) marked.push([number, mark, tip, i > 3]);
        });

        place.replaceChildren(svg);
        if (total !== undefined) {
            // On the line of the name at the top
            const words = document.createElement('p');
            words.className = 'total';
            words.style.top = `${cy - radius - 23}px`;
            const sum = document.createElement('b');
            sum.textContent = total;
            words.append('Total', sum);
            place.prepend(words);
        }
        // The arrow is on the outer side of its value, whose width is only known now.
        for (const [number, mark, tip, before] of marked) {
            const start = number.getStartPositionOfChar(0);
            const end = number.getEndPositionOfChar(number.getNumberOfChars() - 1);
            const at = [before ? start.x - 15 : end.x + 5, start.y - 8].map(Math.round);
            svg.append(draw('path', { class: mark, d: ARROWS[mark], transform: `translate(${at})`, 'data-tip': tip }));
        }
    };
})();
