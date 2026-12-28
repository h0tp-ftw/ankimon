// The Charts window: three reference charts, one page, switched by the
// dropdown behind the title.
//
// The window pushes all chart data once through window.initializeCharts
// (charts.py, on load and on every show); navigation between the three
// sections is local to the page, so it needs no QWebChannel.
(function () {
    'use strict';

    const CHARTS = ['matchups', 'natures', 'generations'];

    const switcher = document.getElementById('nav-switcher');
    const trigger = document.getElementById('nav-trigger');
    if (!switcher || !trigger) return;
    const menu = document.getElementById('nav-menu');
    const title = document.getElementById('nav-title');
    const items = Array.from(menu.querySelectorAll('.nav-menu-item'));

    let current = 'matchups';

    // ---- The dropdown (same menu as the web shell's switcher) ----

    const isOpen = () => !menu.classList.contains('hidden');

    // One cursor for the mouse and the keyboard: it is always on the focused place.
    function moveTo(item) {
        items.forEach(other => other.classList.toggle('current', other === item));
        item.focus({preventScroll: true});
    }

    function open() {
        menu.classList.remove('hidden');
        trigger.setAttribute('aria-expanded', 'true');
        moveTo(items.find(item => item.dataset.chart === current) || items[0]);
    }

    function close() {
        // A click on another control keeps the focus it just took.
        const lost = document.activeElement === document.body || menu.contains(document.activeElement);
        menu.classList.add('hidden');
        trigger.setAttribute('aria-expanded', 'false');
        if (lost) trigger.focus({preventScroll: true});
    }

    function onKeyDown(event) {
        // Only a click opens the menu, or Enter and Space, which click the title. The
        // title keeps the focus after closing, so the arrows belong to the chart.
        if (!isOpen()) return;
        const index = items.indexOf(document.activeElement);
        const next = {
            ArrowDown: index + 1, ArrowUp: index - 1,
            Home: 0, End: -1,
        }[event.key];
        if (next !== undefined) {
            moveTo(items[(next + items.length) % items.length]);
        } else if (event.key === 'Escape' || event.key === 'Tab') {
            close();
        }
        // Tab, Enter and Space still do what the browser does with them.
        event.stopPropagation();
        if (!['Tab', 'Enter', ' '].includes(event.key)) event.preventDefault();
    }

    trigger.addEventListener('click', () => (isOpen() ? close() : open()));
    switcher.addEventListener('keydown', onKeyDown);
    document.addEventListener('click', event => {
        // The dimmed page belongs to the menu element, around its places.
        if (isOpen() && (event.target === menu || !switcher.contains(event.target))) close();
    }, true);
    document.addEventListener('visibilitychange', () => {
        if (document.hidden && isOpen()) close();
    });
    // Keep the focus on the place when the player clicks beside it.
    menu.addEventListener('mousedown', event => event.preventDefault());
    items.forEach(item => {
        item.addEventListener('pointermove', event => {
            if (event.pointerType === 'mouse' && !item.classList.contains('current')) moveTo(item);
        });
        item.addEventListener('click', () => {
            close();
            showChart(item.dataset.chart);
        });
    });

    // ---- Switching charts: the title names the chart that is showing ----

    function showChart(id) {
        if (!CHARTS.includes(id)) return;
        current = id;
        CHARTS.forEach(chart => {
            document.getElementById(`chart-${chart}`).classList.toggle('hidden', chart !== id);
        });
        items.forEach(item => {
            const here = item.dataset.chart === id;
            item.classList.toggle('current', here);
            if (here) {
                item.setAttribute('aria-current', 'true');
                if (title) title.textContent = item.querySelector('span')?.textContent || id;
            } else {
                item.removeAttribute('aria-current');
            }
        });
        // The section just became measurable (a hidden one measures zero).
        if (id === 'natures') centerNeutrals();
    }
    window.showChart = showChart;

    // ---- Type Effectiveness ----

    const MULTIPLIER = {2: '2×', 1: '1×', 0.5: '½×', 0: '0×'};
    const CELL_CLASS = {2: 'm2', 1: 'm1', 0.5: 'm05', 0: 'm0'};

    function typeChip(name) {
        const chip = document.createElement('span');
        chip.className = 'px-type';
        chip.style.setProperty('--type', `var(--type-${name.toLowerCase()})`);
        chip.textContent = name;
        return chip;
    }

    // The words of the matchups dialogue, so a push without the matchup file
    // can say so and a later push with one can put them back.
    const matchupsBox = document.querySelector('#chart-matchups .px-dialogue > div');
    const matchupsWords = Array.from(matchupsBox.children);

    function renderMatchups(grid) {
        const count = document.getElementById('matchups-count');
        if (!grid) {
            document.getElementById('matchups-table').replaceChildren();
            count.textContent = 'unavailable';
            const note = document.createElement('p');
            note.textContent = 'The matchup file could not be read. The Natures and the Generations are unaffected.';
            matchupsBox.replaceChildren(note);
            return;
        }
        matchupsBox.replaceChildren(...matchupsWords);
        const headRow = document.createElement('tr');
        const corner = document.createElement('th');
        corner.className = 'corner';
        corner.setAttribute('aria-label', 'Attacking type by defending type');
        corner.textContent = '×';
        headRow.appendChild(corner);
        grid.types.forEach((type, col) => {
            const th = document.createElement('th');
            th.scope = 'col';
            th.dataset.type = type;
            th.dataset.col = col;
            th.tabIndex = 0;
            th.appendChild(typeChip(type));
            headRow.appendChild(th);
        });

        const tbody = document.createElement('tbody');
        grid.rows.forEach((row, rowIndex) => {
            const tr = document.createElement('tr');
            const th = document.createElement('th');
            th.scope = 'row';
            th.dataset.type = grid.types[rowIndex];
            th.dataset.row = rowIndex;
            th.tabIndex = 0;
            th.appendChild(typeChip(grid.types[rowIndex]));
            tr.appendChild(th);
            row.forEach((mult, col) => {
                const td = document.createElement('td');
                td.className = CELL_CLASS[mult] || 'm1';
                td.dataset.row = rowIndex;
                td.dataset.col = col;
                td.textContent = MULTIPLIER[mult] || `${mult}×`;
                tr.appendChild(td);
            });
            tbody.appendChild(tr);
        });

        const thead = document.createElement('thead');
        thead.appendChild(headRow);
        document.getElementById('matchups-table').replaceChildren(thead, tbody);
        document.getElementById('matchups-count').textContent = `${grid.types.length} types`;
    }
    // The grid's spotlight. Everything that is not part of what the cursor is
    // on steps back (.pick dims; .hot stays up):
    //   - on a type chip: its whole row and column;
    //   - on a cell: its row from the left edge up to it, its column from the
    //     top edge down to it, and the two type chips it belongs to — the
    //     attack and the defense are traced to the point of the multiplier.
    const matchupsTable = document.getElementById('matchups-table');

    function beginHighlight() {
        matchupsTable.classList.add('pick');
    }

    function endHighlight() {
        matchupsTable.classList.remove('pick');
        matchupsTable.querySelectorAll('.hot').forEach(cell => cell.classList.remove('hot'));
    }

    function highlight(hot) {
        beginHighlight();
        const up = new Set(hot);
        matchupsTable.querySelectorAll('td, th').forEach(cell => {
            cell.classList.toggle('hot', up.has(cell));
        });
    }

    function pickHeader(row, col) {
        const hot = [];
        matchupsTable.querySelectorAll('th[data-type]').forEach(chip => {
            if ((row !== undefined && chip.dataset.row === row)
                || (col !== undefined && chip.dataset.col === col)) {
                hot.push(chip);
            }
        });
        if (col !== undefined) {
            matchupsTable.querySelectorAll(`td[data-col="${col}"]`).forEach(cell => hot.push(cell));
        }
        if (row !== undefined) {
            matchupsTable.querySelectorAll(`td[data-row="${row}"]`).forEach(cell => hot.push(cell));
        }
        highlight(hot);
    }

    function pickCell(row, col) {
        const at = Number(row), to = Number(col);
        const hot = [
            matchupsTable.querySelector(`th[data-type][data-row="${row}"]`),
            matchupsTable.querySelector(`th[data-type][data-col="${col}"]`),
        ].filter(Boolean);
        // The row up to and with this cell, and the column down to and with it.
        matchupsTable.querySelectorAll(`td[data-row="${row}"]`).forEach(cell => {
            if (Number(cell.dataset.col) <= to) hot.push(cell);
        });
        matchupsTable.querySelectorAll(`td[data-col="${col}"]`).forEach(cell => {
            if (Number(cell.dataset.row) <= at) hot.push(cell);
        });
        highlight(hot);
    }

    matchupsTable.addEventListener('pointerover', event => {
        const chip = event.target.closest('th[data-type]');
        if (chip) {
            pickHeader(chip.dataset.row, chip.dataset.col);
            return;
        }
        const cell = event.target.closest('td[data-row]');
        if (cell) pickCell(cell.dataset.row, cell.dataset.col);
    });
    matchupsTable.addEventListener('focusin', event => {
        const chip = event.target.closest('th[data-type]');
        if (chip) pickHeader(chip.dataset.row, chip.dataset.col);
    });
    matchupsTable.addEventListener('pointerout', event => {
        if (!matchupsTable.contains(event.relatedTarget)) endHighlight();
    });
    matchupsTable.addEventListener('focusout', event => {
        if (!matchupsTable.contains(event.relatedTarget)) endHighlight();
    });

    // ---- Natures ----

    function renderNatures(natures) {
        const tbody = document.querySelector('#natures-table tbody');
        tbody.replaceChildren();
        natures.forEach(nature => {
            const tr = document.createElement('tr');
            const name = document.createElement('th');
            name.scope = 'row';
            name.className = 'nature';
            name.textContent = nature.name;
            tr.appendChild(name);
            if (nature.raised) {
                const up = document.createElement('td');
                up.className = 'up';
                up.textContent = nature.raised;
                const down = document.createElement('td');
                down.className = 'down';
                down.textContent = nature.lowered;
                tr.appendChild(up);
                tr.appendChild(down);
            } else {
                const neutral = document.createElement('td');
                neutral.colSpan = 2;
                neutral.className = 'neutral';
                const label = document.createElement('span');
                label.className = 'neutral-label';
                label.textContent = 'Neutral';
                neutral.appendChild(label);
                tr.appendChild(neutral);
            }
            tbody.appendChild(tr);
        });
        document.getElementById('natures-count').textContent = `${natures.length} natures`;
        centerNeutrals();
    }

    // "Neutral" spans the two stat columns, so centering it there sits it
    // right of the row's true middle. Shift the label left by half the name
    // column it does not cover, measured from the rendered table. (The shift
    // goes on an inline-block: a table cell itself can't take a transform.)
    function centerNeutrals() {
        const table = document.getElementById('natures-table');
        const nameColumn = table.querySelector('tbody .nature');
        if (!nameColumn) return;
        const offset = -nameColumn.getBoundingClientRect().width / 2;
        table.querySelectorAll('.neutral-label').forEach(label => {
            label.style.transform = `translateX(${offset}px)`;
        });
    }
    window.addEventListener('resize', centerNeutrals);

    // Row spotlight: hovering a nature, or either of its stats, keeps that
    // row up and steps the other rows back. Headers never trigger it.
    const naturesTable = document.getElementById('natures-table');

    function clearRows(table) {
        table.classList.remove('pick');
        // `.lit` marks whole rows (natures) and single cells whose span covers
        // a lit row (generations), so clear it wherever it landed.
        table.querySelectorAll('.lit').forEach(el => el.classList.remove('lit'));
    }

    function lightRows(table, from, to) {
        table.classList.add('pick');
        table.querySelectorAll('tbody tr').forEach((tr, i) => {
            tr.classList.toggle('lit', i >= from && i <= to);
        });
    }

    naturesTable.addEventListener('pointerover', event => {
        const tr = event.target.closest('tbody tr');
        if (!tr) {
            clearRows(naturesTable);
            return;
        }
        const index = Array.prototype.indexOf.call(tr.parentNode.children, tr);
        lightRows(naturesTable, index, index);
    });
    naturesTable.addEventListener('pointerout', event => {
        if (!naturesTable.contains(event.relatedTarget)) clearRows(naturesTable);
    });

    // ---- Generations ----

    function renderGenerations(generations) {
        const tbody = document.querySelector('#generations-table tbody');
        tbody.replaceChildren();
        let row = 0;
        generations.forEach((gen, genIndex) => {
            // Consecutive entries from one region share its cell, and the gen
            // and its years span the whole block; a cell remembers which rows
            // it covers (data-r / data-span) so hovering lights exactly them.
            // Whole generations take the band, alternating like the rows of
            // the other tables.
            const genStart = row;
            gen.entries.forEach((entry, i) => {
                let span = 0;
                if (i === 0 || gen.entries[i - 1].region !== entry.region) {
                    span = 1;
                    while (i + span < gen.entries.length
                           && gen.entries[i + span].region === entry.region) {
                        span += 1;
                    }
                }
                entry._span = span;
            });
            gen.entries.forEach((entry, i) => {
                const tr = document.createElement('tr');
                if (genIndex % 2 === 1) tr.classList.add('band');
                const at = row + i;
                if (i === 0) {
                    const genCell = document.createElement('td');
                    genCell.rowSpan = gen.entries.length;
                    genCell.className = 'gen';
                    genCell.dataset.r = genStart;
                    genCell.dataset.span = gen.entries.length;
                    genCell.textContent = gen.gen;
                    const years = document.createElement('td');
                    years.rowSpan = gen.entries.length;
                    years.dataset.r = genStart;
                    years.dataset.span = gen.entries.length;
                    years.textContent = gen.years;
                    tr.appendChild(genCell);
                    tr.appendChild(years);
                }
                if (entry._span > 0) {
                    const regionCell = document.createElement('td');
                    regionCell.rowSpan = entry._span;
                    regionCell.dataset.r = at;
                    regionCell.dataset.span = entry._span;
                    regionCell.textContent = entry.region;
                    tr.appendChild(regionCell);
                }
                const titles = document.createElement('td');
                titles.dataset.r = at;
                titles.textContent = entry.titles;
                const total = document.createElement('td');
                total.className = 'number';
                total.dataset.r = at;
                total.textContent = entry.total;
                tr.appendChild(titles);
                tr.appendChild(total);
                tbody.appendChild(tr);
            });
            row += gen.entries.length;
        });
        document.getElementById('generations-count').textContent =
            `${generations.length} generations`;
    }

    const generationsTable = document.getElementById('generations-table');

    generationsTable.addEventListener('pointerover', event => {
        const cell = event.target.closest('tbody td, tbody th');
        if (!cell || cell.dataset.r === undefined) {
            clearRows(generationsTable);
            return;
        }
        const start = Number(cell.dataset.r);
        const span = Number(cell.dataset.span || 1);
        // A game lights its own row; a region or a gen lights every row it
        // spans — Sun and Moon alone, both Alola games, or all of VII. Each
        // cell lights by the rows it covers, not by the row it sits in: the
        // gen, the years and a shared region sit in the span's first row and
        // have to stay up while any of their rows is lit.
        const from = start, to = start + span - 1;
        generationsTable.classList.add('pick');
        generationsTable.querySelectorAll('tbody td').forEach(td => {
            const at = Number(td.dataset.r);
            const covers = Number(td.dataset.span || 1);
            td.classList.toggle('lit', at <= to && at + covers - 1 >= from);
        });
    });
    generationsTable.addEventListener('pointerout', event => {
        if (!generationsTable.contains(event.relatedTarget)) clearRows(generationsTable);
    });

    // ---- The credit links hand their URL to the window, which opens it in
    // the user's browser (charts.py intercepts the navigation). ----

    document.querySelectorAll('a[data-url]').forEach(anchor => {
        anchor.addEventListener('click', event => {
            event.preventDefault();
            window.location.href = anchor.dataset.url;
        });
    });

    // ---- Data from the window ----

    window.initializeCharts = function (data, chart) {
        if (!data) return;
        renderMatchups(data.matchups);
        endHighlight();
        renderNatures(data.natures);
        renderGenerations(data.generations);
        if (chart) showChart(chart);
    };
})();
