// The tools for blowing the page apart in three dimensions (wreck-3d.js): colors, ways to cut
// the page, a canvas of big pixels to draw on, and the picture of the live page.
const WreckTools = (() => {
    'use strict';

    const CELL = 4;   // One big pixel
    const DITHER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);

    const grain = (x, y) => DITHER[(y & 3) * 4 + (x & 3)];
    const boxOf = selector => document.querySelector(selector).getBoundingClientRect();
    const newCanvas = (width, height) => Object.assign(document.createElement('canvas'), {width, height});
    // A color as one number, the way ImageData keeps it. An ink can be made thinner, too.
    function ink(color, alpha = 255) {
        if (color.at) color = [5, 3, 1].reduce((sum, i) => sum * 256 + parseInt(color.slice(i, i + 2), 16), 0);
        return ((color & 0xffffff) | (alpha << 24)) >>> 0;
    }
    const ICE = ['#1f4f73', '#86dcff', '#ecfaff'];
    const VOID = ['#04050c', '#0d1230'];
    // How a body looks if its act does not say. A painter gives an ink, or 0, for each cell.
    const PAINT = {
        rim: (x, y, depth, lit, {tones: [, mid, bright]}) => (depth < 1.2 ? lit > 0 ? bright : mid : 0),
        back: (x, y, depth, lit, {tones: [dark, mid]}) => (depth < 1.2 || (depth < 5 ? lit > 0 : depth / 14 + lit * 0.2 < grain(x, y)) ? mid : dark),
        wall: (x, y, depth, lit, {thick, tones: [dark, mid, bright]}) => (y < 1 ? lit > 0 ? bright : mid : (lit > 0 ? 0.9 : 0.35) - y * CELL / thick * 0.6 > grain(x, y) ? mid : dark),
    };

    // ---- Where the page breaks. Shapes are convex, run clockwise and are measured in cells. ----

    const middle = shape => [0, 1].map(axis => shape.reduce((sum, point) => sum + point[axis], 0) / shape.length);
    const sidesOf = shape => shape.map(([ax, ay], i) => {
        const [bx, by] = shape[(i + 1) % shape.length];
        const length = Math.hypot(bx - ax, by - ay) || 1;
        return {ax, ay, bx, by, length, lit: (bx - ax - by + ay) / length};  // Light falls from the top left.
    });
    const area = shape => sidesOf(shape).reduce((sum, {ax, ay, bx, by}) => sum + ax * by - bx * ay, 0) / 2;

    // Both sides of a straight cut through a point. At angle 0 the upper side comes first.
    function split(shape, x, y, angle) {
        const side = point => {
            const away = (point[0] - x) * Math.sin(angle) - (point[1] - y) * Math.cos(angle);
            return Math.abs(away) < 1e-6 ? 0 : away;
        };
        return [1, -1].map(sign => shape.flatMap((point, i) => {
            const next = shape[(i + 1) % shape.length];
            const [a, b] = [side(point) * sign, side(next) * sign];
            const crossing = point.map((value, axis) => value + (next[axis] - value) * a / (a - b));
            return [...(a >= 0 ? [point] : []), ...(a * b < 0 ? [crossing] : [])];
        }));
    }

    // Keeps what of the shapes lies on the page and around the scene.
    function around({w, h, scene: [left, top, right, bottom]}, shapes) {
        const [above, onRight, below, onLeft] = [0, 0.5, 1, 1.5].map(n => n * Math.PI);
        const cuts = [
            [0, 0, above], [w, 0, onRight], [0, h, below], [0, 0, onLeft],
            [0, top, above, true], [right, 0, onRight, true], [0, bottom, below, true], [left, 0, onLeft, true],
        ];
        return shapes.flatMap(shape => cuts.flatMap(([x, y, angle, keep]) => {
            const [outside, inside] = split(shape, x, y, angle);
            shape = inside;
            return keep ? [outside] : [];
        })).filter(shape => shape.length > 2 && area(shape) > 6);
    }

    // Cracks run from the corners of the scene to those of the page. Then the largest piece
    // breaks, again and again. Near the Pokémon the pieces are smaller.
    function shards({w, h, x, y, scene: [left, top, right, bottom], random}, count) {
        const page = [[0, 0], [w, 0], [w, h], [0, h]];
        const scene = [[left, top], [right, top], [right, bottom], [left, bottom]];
        const shapes = page.map((corner, i) => [corner, page[(i + 1) % 4], scene[(i + 1) % 4], scene[i]]);
        const weight = shape => {
            const [mx, my] = middle(shape);
            return area(shape) / (110 + Math.hypot(mx - x, my - y));
        };
        for (let i = shapes.length; i < count; i++) {
            const shape = shapes.sort((a, b) => weight(a) - weight(b)).pop();
            // Mostly across the longest line, sometimes along it for a splinter.
            const lines = shape.flatMap(([ax, ay]) => shape.map(([bx, by]) => [Math.hypot(bx - ax, by - ay), Math.atan2(by - ay, bx - ax)]));
            const [length, angle] = lines.reduce((a, b) => (b[0] > a[0] ? b : a));
            const splinter = area(shape) > length ** 2 * 0.3 && random() < 0.3;
            const slant = splinter ? (random() - 0.5) * 0.6 : Math.PI / 2 + (random() - 0.5) * 1.3;
            shapes.push(...split(shape, ...middle(shape), angle + slant).filter(part => part.length > 2));
        }
        return shapes;
    }

    // Upright boxes of about this size. They keep to the edges of the scene and of the text.
    function grid(stage, width, height = width) {
        const {w, h, scene: [left, top, right, bottom]} = stage;
        const spans = (stops, step) => stops.slice(1).flatMap((stop, i) => {
            const count = Math.max(Math.round((stop - stops[i]) / step), 1);
            return Array.from({length: count}, (_, k) => [k, k + 1].map(n => Math.round(stops[i] + (stop - stops[i]) * n / count)));
        });
        const text = Math.max(Math.floor(boxOf('#dialogue').top / CELL) - 1, bottom);
        const columns = spans([0, left, right, w], width);
        return around(stage, spans([0, top, bottom, text, h], height).flatMap(([a, b]) => columns.map(([c, d]) => [[c, a], [d, a], [d, b], [c, b]])));
    }

    // At angle 0 the strips lie, from top to bottom. At a right angle they stand, from right to left.
    function strips(stage, count, angle = 0) {
        const {w, h} = stage;
        let rest = [[0, 0], [w, 0], [w, h], [0, h]];
        const [sin, cos] = [Math.sin(angle), Math.cos(angle)];
        const along = rest.map(([x, y]) => y * cos - x * sin);
        const [from, to] = [Math.min(...along), Math.max(...along)];
        return around(stage, Array.from({length: count}, (_, i) => {
            const at = from + (to - from) * (i + 1) / count;
            const [strip, others] = split(rest, -sin * at, cos * at, angle);
            rest = others;
            return strip;
        }));
    }

    // Wedges around the Pokémon, cut into rings where the `radii` are.
    function rings(stage, radii, wedges) {
        const {w, h, x, y} = stage;
        const at = (radius, k) => [x + Math.cos(k / wedges * 2 * Math.PI) * radius, y + Math.sin(k / wedges * 2 * Math.PI) * radius];
        return around(stage, [...radii, Math.hypot(w, h) * 1.2].flatMap((outer, i) => Array.from({length: wedges}, (_, k) => (
            [...(i ? [at(radii[i - 1], k + 1)] : []), at(i && radii[i - 1], k), at(outer, k), at(outer, k + 1)]))));
    }

    // The cells of a shape, row by row, up to [left, top, right, bottom]. Two shapes round the
    // line between them alike, so they fit.
    function rowsOf(shape, [low, first, wide, high]) {
        const ys = shape.map(point => point[1]);
        const [sides, rows] = [sidesOf(shape), []];
        for (let row = Math.max(Math.floor(Math.min(...ys)), first); row < Math.min(Math.ceil(Math.max(...ys)), high); row++) {
            const ends = sides.filter(({ay, by}) => (ay > row + 0.5) !== (by > row + 0.5))
                .map(({ax, ay, bx, by}) => Math.min(Math.max(Math.round(ax + (bx - ax) * (row + 0.5 - ay) / (by - ay)), low), wide));
            const [from, to] = [Math.min(...ends), Math.max(...ends)];
            if (to > from) rows.push([row, from, to]);
        }
        return rows;
    }

    // Where the rows are in px, and their stepped outline: down the left side, and up the right.
    function outlineOf(rows) {
        const [left, right] = [Math.min(...rows.map(row => row[1])), Math.max(...rows.map(row => row[2]))].map(n => n * CELL);
        const [top, bottom] = [rows[0][0] * CELL, (rows[rows.length - 1][0] + 1) * CELL];
        const outline = `M${left} ${top}` + rows.map(([row, from]) => `H${from * CELL}V${(row + 1) * CELL}`).join('')
            + [...rows].reverse().map(([row, , to]) => `H${to * CELL}V${row * CELL}`).join('') + 'Z';
        return {left, top, right, bottom, outline};
    }

    // One canvas for each painter, with one dot for each cell. The box is in px.
    function paintCells(shape, rows, [left, top, right, bottom], body, painters) {
        const [x, y, width, height] = [left, top, right - left, bottom - top].map(n => n / CELL);
        const sides = sidesOf(shape);
        const images = painters.map(() => new ImageData(width, height));
        const inks = images.map(image => new Uint32Array(image.data.buffer));
        for (const [row, from, to] of rows) for (let column = from; column < to; column++) {
            let [depth, light] = [Infinity, 0];
            for (const {ax, ay, bx, by, length, lit} of sides) {
                const away = ((row + 0.5 - ay) * (bx - ax) - (column + 0.5 - ax) * (by - ay)) / length;
                if (away < depth) [depth, light] = [away, lit];
            }
            painters.forEach((paint, k) => (inks[k][(row - y) * width + column - x] = paint(column, row, depth, light, body)));
        }
        return images.map(image => {
            const canvas = newCanvas(width, height);
            canvas.getContext('2d').putImageData(image, 0, 0);
            return canvas;
        });
    }

    // ---- A canvas of big pixels. Colors are inks, and places are rounded to whole cells. ----

    // `open` tells for each cell if one can draw there. The stars come from x and y.
    function makeLayer({w, h, x: cx, y: cy}, open) {
        const image = new ImageData(w, h);
        const canvas = newCanvas(w, h);
        canvas.style.width = `${w * CELL}px`;
        const layer = {canvas, data: new Uint32Array(image.data.buffer), open: new Uint8Array(w * h).fill(open)};
        layer.show = () => canvas.getContext('2d').putImageData(image, 0, 0);
        layer.dot = (x, y, color) => {
            [x, y] = [Math.round(x), Math.round(y)];
            if (x >= 0 && x < w && y >= 0 && y < h && layer.open[y * w + x]) layer.data[y * w + x] = color;
        };
        layer.line = (ax, ay, bx, by, color) => {
            const steps = Math.min(Math.ceil(Math.max(Math.abs(bx - ax), Math.abs(by - ay), 1)), 999);
            for (let i = 0; i <= steps; i++) layer.dot(ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps, color);
        };
        // From one radius to another, so from 0 it is a disc. `squash` below 1 lays it down.
        layer.ring = (x, y, inner, outer, color, squash = 1) => {
            for (let row = Math.max(Math.floor(y - outer * squash), 0); row <= Math.min(y + outer * squash, h - 1); row++) {
                for (let column = Math.max(Math.floor(x - outer), 0); column <= Math.min(x + outer, w - 1); column++) {
                    const far = Math.hypot(column - x, (row - y) / squash);
                    if (far >= inner && far < outer) layer.dot(column, row, color);
                }
            }
        };
        // A cut gem of up to 5 cells across
        layer.gem = (x, y, size, [dark, mid, bright]) => {
            for (let sy = -size; sy <= size; sy++) for (let sx = Math.abs(sy) - size; sx <= size - Math.abs(sy); sx++) {
                layer.dot(x + sx, y + sy, sx + sy < 0 || !size ? bright : sx + sy ? dark : mid);
            }
        };
        // Bits that fly off, slow down and fall. They take turns with two sets of colors.
        layer.crumbs = (crumbs, time, tones) => crumbs.forEach(({x, y, start, dx, dy, life}, i) => {
            const age = time - start;
            if (age < 0 || age > life) return;
            const go = 1 - Math.exp(-age / 420);
            const size = age > life * 0.7 ? 0 : i % 7 === 0 ? 2 : i % 3 === 0 ? 1 : 0;
            layer.gem(x + dx * go, y + dy * go - age * 0.012 + age * age * 0.00005, size, tones[i % 2]);
        });
        // Soft light without blending: a level of 1.5 mixes the first and the second tone, and
        // below 1 the ground shows. `tones` is a list, or a function that gives one for a cell.
        layer.fill = (tones, level) => {
            for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) {
                const n = layer.open[i] ? Math.floor(level(x, y, i) + grain(x, y)) : 0;
                if (n < 1) continue;
                const list = tones.call ? tones(x, y) : tones;
                layer.data[i] = list[Math.min(n, list.length) - 1];
            }
        };
        // Stars rush out of the Pokémon at the burst, and drift from then on.
        layer.stars = (time, pale, white = 0xffffffff, count = 260) => {
            const rush = time < 0 ? 0 : Math.exp(-time / 420);
            for (let k = 0; k < count; k++) {
                const near = 0.35 + (k * 29 % 31) / 48;
                const [dx, dy] = [Math.cos(k * 2.399963), Math.sin(k * 2.399963)];
                const far = ((k * 0.618034 + (time < 0 ? 0 : 0.5 - rush / 2 + time / 60000) * near) % 1) ** 0.8 * Math.hypot(w, h);
                const [x, y] = [cx + dx * far, cy + dy * far];
                for (let tail = Math.floor(26 * rush * near); tail > 0; tail--) layer.dot(x - dx * tail, y - dy * tail, pale);
                if (near > 0.84) for (const side of [-1, 1]) [[side, 0], [0, side]].forEach(([sx, sy]) => layer.dot(x + sx, y + sy, pale));
                layer.dot(x, y, near > 0.6 ? white : pale);
            }
        };
        return layer;
    }

    // ---- The picture of the page. It is drawn from the live elements, in about 5 ms. ----

    const frames = {};
    const frame = source => frames[source] ||= Object.assign(new Image(), {src: source.slice(5, -2)});

    function paintBox(context, style, {left, top, right, bottom, width, height}) {
        const step = style.clipPath === 'none' ? 0 : parseFloat(style.getPropertyValue('--step')) || 0;
        const fill = (color, ...box) => {
            context.fillStyle = color;
            context.fillRect(...box);
        };
        context.save();
        context.beginPath();
        context.rect(left + step, top, width - 2 * step, height);
        context.rect(left, top + step, width, height - 2 * step);
        context.clip();
        fill(style.backgroundColor, left, top, width, height);
        // The open section has its plate over its line, both in the background.
        if (style.backgroundSize.startsWith('calc(100% - ')) {
            const plate = style.getPropertyValue('--plate').trim(), edge = 2 + step;
            fill(plate, left + 2, top + edge, width - 4, height - 2 * edge);
            fill(plate, left + edge, top + 2, width - 2 * edge, height - 4);
        }
        const [, color, line] = style.boxShadow.match(/^(rgb.*?\)) 0px 0px 0px (\d+)px inset/) || [];
        context.strokeStyle = color;
        context.lineWidth = line * 2;
        if (line) context.strokeRect(left, top, width, height);
        if (style.borderRightStyle === 'solid') fill(style.borderRightColor, right - 1, top, 1, height);
        if (style.borderBottomStyle === 'solid') fill(style.borderBottomColor, left, bottom - 1, width, 1);
        if (style.borderImageSource !== 'none') {
            const parts = (start, end) => [[0, 12, start, 12], [12, 8, start + 12, end - start - 24], [20, 12, end - 12, 12]];
            for (const [sx, sw, x, w] of parts(left, right)) {
                for (const [sy, sh, y, h] of parts(top, bottom)) context.drawImage(frame(style.borderImageSource), sx, sy, sw, sh, x, y, w, h);
            }
        }
        context.restore();
    }

    function paintText(context, style, text, x, y) {
        context.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
        context.letterSpacing = style.letterSpacing === 'normal' ? '0px' : style.letterSpacing;
        // The foil of a shiny name is its background, and the text has no color.
        context.fillStyle = style.color === 'rgba(0, 0, 0, 0)' ? style.getPropertyValue('--shiny') : style.color;
        context.fillText(text, x, y + context.measureText(text).fontBoundingBoxAscent);
    }

    function paintPage() {
        const canvas = newCanvas(innerWidth * devicePixelRatio, innerHeight * devicePixelRatio);
        const context = canvas.getContext('2d');
        context.scale(devicePixelRatio, devicePixelRatio);
        context.imageSmoothingEnabled = false;
        const range = document.createRange();
        const skipped = '.battle-scene, .sr-only, .nav-chevron';
        const shown = node => node.nodeType === 3 || (!node.matches(skipped) && getComputedStyle(node).display !== 'none');
        const walker = document.createTreeWalker(document.querySelector('.app-container'), 5, node => (shown(node) ? 1 : 2));
        for (let node = walker.root; node; node = walker.nextNode()) {
            const style = getComputedStyle(node.nodeType === 3 ? node.parentElement : node);
            if (style.visibility === 'hidden') continue;
            if (node.nodeType === 3) {
                // Word by word, so that each is where the page has it, on any line.
                for (const {0: word, index} of node.data.matchAll(/\S+/g)) {
                    range.setStart(node, index);
                    range.setEnd(node, index + word.length);
                    const {left, top} = range.getBoundingClientRect();
                    paintText(context, style, word, left, top);
                }
                continue;
            }
            const box = node.getBoundingClientRect();
            if (node.tagName !== 'IMG') {
                paintBox(context, style, box);
                // A button is its line, and the plate inside it is a pseudo-element.
                const plate = node.matches('.px-button') && getComputedStyle(node, '::before');
                if (plate && plate.content !== 'none') {
                    const {left, top, right, bottom, width, height} = box;
                    paintBox(context, plate, {left: left + 2, top: top + 2, right: right - 2, bottom: bottom - 2, width: width - 4, height: height - 4});
                }
            }
            else if (node.naturalWidth) {
                const scale = Math.min(box.width / node.naturalWidth, box.height / node.naturalHeight);
                const [w, h] = [node.naturalWidth * scale, node.naturalHeight * scale];
                context.globalAlpha = style.opacity;
                context.drawImage(node, box.left + (box.width - w) / 2, box.top + (box.height - h) / 2, w, h);
                context.globalAlpha = 1;
            }
            // CSS writes "In battle" on the tile of the attacker.
            const words = node.matches('.chosen .replay-member-line') && getComputedStyle(node, '::after');
            if (words) paintText(context, words, words.content.slice(1, -1), box.left, box.top);
        }
        return canvas;
    }

    return {CELL, ICE, VOID, PAINT, grain, ink, boxOf, newCanvas, middle, sidesOf, rowsOf, outlineOf, paintCells, cuts: {split: (stage, ...how) => split(...how), around, shards, grid, strips, rings}, makeLayer, paintPage};
})();
