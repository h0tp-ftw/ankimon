// Profile screen: the trainer, stats, team, recent catches, badges and the
// sprite chooser. Python pushes the data (see profile_data.py) through
// initializeProfile when the screen opens and liveRefreshProfile after gameplay.

(function () {
    'use strict';

    const SPRITES = '../user_files/sprites';
    const TEAM_SIZE = 6;

    const state = {
        data: null,
        sprites: null,      // A promise for every sprite, once the chooser has opened
        renaming: false,
        exporting: false,
        cursor: null,       // What the mouse or keyboard is on
        hidden: null,       // What had the focus until a resize hid it
        noticeTimer: null,  // Set while the dialogue box shows a result
        recent: null,       // Ids in Recent catches, to spot a new one
    };
    let trainer = null;
    let nav = null;

    const $ = selector => document.querySelector(selector);
    const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
    const part = name => $(`[data-part="${name}"]`);

    // Names can come from an imported save, so text and image paths are only
    // ever set as properties. Nothing here builds HTML from a string.
    function node(tag, className, parent, text) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (tag === 'button') element.type = 'button';
        if (text != null) element.textContent = text;
        parent?.append(element);
        return element;
    }
    function picture(src, parent) {
        const image = node('img', '', parent);
        image.alt = '';
        image.loading = 'lazy';
        hideIfMissing(image);
        image.src = src;
        return image;
    }
    // Sprites are downloaded after the add-on is installed.
    function hideIfMissing(image) {
        image.addEventListener('error', () => { image.style.visibility = 'hidden'; });
        image.addEventListener('load', () => { image.style.visibility = ''; });
    }
    const number = value => (Number(value) || 0).toLocaleString();
    const itemSprite = name => `${SPRITES}/items/${name}.png`;
    const isVisible = element => !!element?.getClientRects().length;

    function fill(element, text) {
        if (element.textContent !== text) element.textContent = text;
    }
    // A text can have a Pokémon's name in it. The marks around that of a shiny one or a
    // gift say what goes in foil, after the words that only screen readers get.
    const MARK = '\uE000';
    const nameOf = ({n, s, g}) => (s || g ? ['', `${s ? 'Shiny ' : ''}${g ? 'Gift ' : ''}`, n, ''].join(MARK) : n);
    function fillName(element, text) {
        const [before, words, name, after] = text.split(MARK);
        if (!name) return fill(element, text);
        if (element.textContent === before + words + name + after) return;
        const foil = node('span', words.trim().toLowerCase().replace(/\w+/g, 'px-$&'));
        node('span', 'sr-only', foil, words);
        foil.append(name);
        element.replaceChildren(before, foil, after);
    }

    // What the dialogue box says about an element.
    function describe(element, text, detail = '', icon = '') {
        Object.assign(element.dataset, {help: text, detail, icon});
        return element;
    }

    // ---------------- Trainer and stats ----------------
    const STATS = {
        cash: {icon: 'nugget', value: d => `${number(d.cash)}¥`, help: 'Spend it in the Mart.'},
        total: {icon: 'rare-candy', value: d => number(d.total_xp), help: 'All the trainer XP you have earned.'},
        caught: {icon: 'poke-ball', value: d => number(d.caught), help: 'Pokémon you own now.'},
        dex: {icon: 'wide-lens', value: d => number(d.dex_seen), help: 'Different species you have caught.', detail: 'Pokémon you released still count.'},
        shinies: {icon: 'shiny-stone', value: d => number(d.shinies), help: 'Shiny Pokémon you own now.'},
        rate: {
            icon: 'star-piece',
            value: d => (d.caught > 0 && d.shinies > 0 ? `1 in ${number(Math.round(d.caught / d.shinies))}` : '—'),
            help: 'How often a Pokémon you own is shiny.',
        },
        encounters: {icon: 'safari-ball', value: d => number(d.total_encounters), help: 'Wild Pokémon you have encountered.'},
        defeated: {icon: 'muscle-band', value: d => number(d.total_defeated), help: 'Wild Pokémon you have defeated.'},
    };

    function renderTrainer(data) {
        const portrait = part('portrait');
        if (portrait.dataset.icon !== data.sprite_url) {
            portrait.replaceChildren();
            if (data.sprite_url) picture(data.sprite_url, portrait);
        }
        describe(portrait, 'This is you!', 'Click to change your sprite.', data.sprite_url);
        describe($('[data-action="rename"]'), 'Change your trainer name.', '', data.sprite_url);
        describe($('[data-action="sprite"]'), 'Choose how your trainer looks.', '', data.sprite_url);
        describe($('#export-card'), 'Make a picture of your trainer card.', 'It goes to your clipboard, ready to show off.', data.sprite_url);
        describe($('[data-action="team"]'), 'Choose the Pokémon on your team.', '', itemSprite('great-ball'));
        for (const [name, [text, icon]] of Object.entries(TABS)) describe(tab(name), text, '', itemSprite(icon));

        const name = data.name || 'Trainer';
        const host = part('name');
        if (!state.renaming) {
            const button = host.firstElementChild || node('button', 'trainer-name', host);
            button.dataset.stop = '';
            fill(button, name);
            describe(button, `Your trainer is called ${name}.`, 'Click to change it.', data.sprite_url);
        }
        fill(part('league'), data.league || 'Unranked');

        const {xp, next, level} = progress(data);
        const percent = next > 0 ? Math.min(100, Math.round((xp / next) * 100)) : 0;
        fill(part('level'), `Lv ${level}`);
        fill(part('xp'), next > 0 ? `${number(xp)}/${number(next)} XP` : `${number(xp)} XP`);
        const bar = part('xp-bar');
        bar.style.setProperty('--level', `${percent}%`);
        bar.setAttribute('aria-valuenow', percent);
        bar.setAttribute('aria-valuetext', part('xp').textContent);

        const hour = new Date().getHours();
        fill(part('greeting'), `${hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'}, ${name}!`);

        for (const [key, stat] of Object.entries(STATS)) {
            const value = $(`[data-stat="${key}"]`);
            const before = value.textContent;
            fill(value, stat.value(data));
            if (before && before !== value.textContent) flash(value);
            describe(value.parentElement, stat.help, stat.detail, itemSprite(stat.icon));
        }
    }

    function progress(data) {
        return {xp: Number(data.xp) || 0, next: Number(data.xp_for_next_level) || 0, level: Number(data.level) || 0};
    }

    function flash(element) {
        element.classList.remove('changed');
        void element.offsetWidth;  // Restarts the animation.
        element.classList.add('changed');
    }

    // ---------------- Pokémon and badges ----------------
    // Rebuild a list only when it has changed, so that a live update leaves the
    // cursor and any animation alone. Tab enters the list once.
    function renderList(list, items, build) {
        const signature = JSON.stringify(items);
        if (list.signature === signature) return;
        const cursor = list.contains(state.cursor) ? state.cursor : null;
        const focused = cursor === document.activeElement;
        list.signature = signature;
        list.replaceChildren(...items.map(build));
        setTabStops(list);
        if (!cursor) return;
        const stops = $$('[data-stop]', list);
        const again = stops.find(stop => stop.dataset.key === cursor.dataset.key) || stops[0];
        if (focused) focusOn(again);
        else state.cursor = again;
    }
    function setTabStops(group, current) {
        $$('[data-stop]', group).forEach((stop, index) => {
            stop.tabIndex = (current ? stop === current : index === 0) ? 0 : -1;
        });
    }

    // A tile with a click action is a button. The others are items to look at.
    function tile(className, key, {src, name, note, action}) {
        const element = node(action ? 'button' : 'div', `px-tile ${className}`);
        if (!action) element.setAttribute('role', 'listitem');
        element.dataset.stop = '';
        element.dataset.key = key;
        if (src) picture(src, element);
        else node('span', 'slot', element);
        const text = node('span', 'label', element);
        const label = node('b', '', text);
        fillName(label, name);
        const [plain, , inFoil] = name.split(MARK);
        label.classList.toggle('short', (inFoil || plain).length <= 10);  // "Nidoran-F" stays on one line.
        if (note) node('small', '', text, note);
        return element;
    }
    const spriteOf = pokemon => pokemon.sprite || `${SPRITES}/front_default/0.png`;
    const levelOf = pokemon => `Lv ${pokemon.l}`;

    function pokemonTile(pokemon, key, action = false) {
        const [src, name] = [spriteOf(pokemon), nameOf(pokemon)];
        return describe(tile('mon', key, {src, name, note: levelOf(pokemon), action}), `${name}, ${levelOf(pokemon)}.`, '', src);
    }

    function renderTeam(data) {
        const team = (data.team || []).slice(0, TEAM_SIZE);
        fill(part('team-count'), `${team.length}/${TEAM_SIZE}`);
        const slots = Array.from({length: TEAM_SIZE}, (_, index) => team[index] || null);
        renderList(part('team'), slots, (pokemon, index) => {
            if (!pokemon) {
                const slot = tile('mon empty', `slot:${index}`, {name: 'Empty', action: true});
                return describe(slot, 'There is room on your team.', 'Click to add a Pokémon.', itemSprite('great-ball'));
            }
            const element = pokemonTile(pokemon, `team:${pokemon.id}`, true);
            const types = (pokemon.ti || pokemon.types || []).join(' and ');
            element.dataset.detail = `${types ? `${types} type. ` : ''}Click to manage.`;
            return element;
        });
    }

    function renderRecent(data, live) {
        const recent = (data.recent || []).slice(0, TEAM_SIZE);
        const isNew = pokemon => live && state.recent && !state.recent.has(pokemon.id);
        const list = part('recent');
        renderList(list, recent.length ? recent : [null], pokemon => {
            if (!pokemon) return node('p', 'none-yet', null, 'Pokémon you catch show up here.');
            const element = pokemonTile(pokemon, `recent:${pokemon.id}`);
            element.classList.toggle('just-caught', !!isNew(pokemon));
            return element;
        });
        const [latest] = recent;
        // An opened gift is not a catch, and its own pop-up shows it.
        if (latest && isNew(latest) && !state.renaming && !$('dialog[open]')) {
            notice(`You caught ${nameOf(latest)}!`, `It is ${levelOf(latest)}.`, spriteOf(latest));
        }
        state.recent = new Set(recent.map(pokemon => pokemon.id));
    }

    // The Pokémon beside the trainer
    const FRIENDS = {
        favorite: {note: () => 'Favorite', help: () => 'Your main Pokémon.', none: 'Your main Pokémon shows up here.'},
        highest: {note: p => `Highest level: ${p.l}`, help: p => `Your highest-level Pokémon, at ${levelOf(p)}.`, none: 'Your highest-level Pokémon shows up here.'},
        friendship: {note: () => 'Best friend', help: p => `Your closest friend. Friendship: ${number(p.fr)}.`, none: 'The Pokémon that likes you most shows up here.'},
    };
    function renderFriends(data) {
        for (const [key, friend] of Object.entries(FRIENDS)) {
            const pokemon = data[key]?.n ? data[key] : null;
            renderList($(`[data-mon="${key}"]`), [pokemon], () => {
                const about = pokemon
                    ? {src: spriteOf(pokemon), name: nameOf(pokemon), note: friend.note(pokemon)}
                    : {name: 'None yet', note: friend.note({l: 0}).split(':')[0]};
                return describe(tile('mon', key, about), pokemon ? friend.help(pokemon) : friend.none, '', pokemon ? spriteOf(pokemon) : itemSprite('poke-ball'));
            });
        }
    }

    // Secret badges don't count, or the total would show that there are more.
    function badgeCount(badges) {
        const counted = badges.filter(badge => !badge.secret);
        return `${counted.filter(badge => badge.unlocked).length}/${counted.length}`;
    }

    function aboutBadge(badge) {
        if (badge.secret) return 'A secret badge. It doesn\'t count towards the total.';
        return badge.unlocked ? 'You earned this badge.' : 'You have not earned this badge yet.';
    }

    function renderBadges(data) {
        const badges = data.badge_grid || [];
        const earned = badges.filter(badge => badge.unlocked);
        const others = badges.filter(badge => !badge.unlocked);
        const build = badge => {
            const src = badge.sprite;
            const element = tile('badge', `badge:${badge.id}`, {src, name: badge.name});
            return describe(element, badge.name, aboutBadge(badge), src);
        };
        fill(part('badge-count'), `${badgeCount(badges)} earned`);
        const cursor = state.cursor?.matches('.badge') ? state.cursor : null;
        const focused = cursor === document.activeElement;
        for (const [name, group] of [['earned', earned], ['unearned', others]]) {
            renderList(part(name), group, build);
            part(name).classList.toggle('hidden', !group.length);
        }
        if (cursor && !cursor.isConnected) {
            // It has moved to the other group.
            const again = $(`.badge[data-key="${cursor.dataset.key}"]`);
            if (focused) focusOn(again);
            else state.cursor = again;
        }
        // On its own, either group is explained by the count above it.
        $('#unearned-heading').classList.toggle('hidden', !earned.length || !others.length);
    }

    function render(live = false) {
        if (!state.data) return;
        renderTrainer(state.data);
        renderFriends(state.data);
        renderTeam(state.data);
        renderRecent(state.data, live);
        renderBadges(state.data);
        arrange();
        if (!state.noticeTimer) explain();
    }

    // ---------------- Dialogue box ----------------
    function say(text, detail = '', icon = '', isError = false) {
        fillName($('#help-text'), text);
        fill($('#help-detail'), detail);
        $('#profile-help').classList.toggle('error', isError);
        const image = $('#profile-help img');
        image.hidden = !icon;
        if (icon && image.getAttribute('src') !== icon) image.src = icon;
    }

    // Explain what the cursor is on. Before the player points at anything, say
    // how far the next level is.
    function explain() {
        if (state.noticeTimer || !state.data) return;
        if (state.renaming) {
            const empty = part('name').querySelector('[aria-invalid]');
            if (empty) say('Your trainer needs a name.', 'Escape keeps the old one.', state.data.sprite_url);
            else say('What is your name?', 'Enter saves it. Escape keeps the old one.', state.data.sprite_url);
            return;
        }
        const target = state.cursor?.isConnected ? state.cursor : null;
        if (target) {
            say(target.dataset.help, target.dataset.detail, target.dataset.icon);
            return;
        }
        const {xp, next, level} = progress(state.data);
        const goal = next > 0 ? `${number(Math.max(0, next - xp))} XP to Lv ${level + 1}.` : 'Win a battle to reach Lv 1.';
        say(goal, 'Point at anything to learn more about it.', itemSprite('water-gem'));
    }

    // Show a result for a moment, then go back to explaining.
    function notice(text, detail, icon, {isError = false, time = isError ? 5000 : 2800} = {}) {
        clearTimeout(state.noticeTimer);
        say(text, detail, icon, isError);
        state.noticeTimer = setTimeout(() => {
            state.noticeTimer = null;
            explain();
        }, time);
    }
    function clearNotice() {
        clearTimeout(state.noticeTimer);
        state.noticeTimer = null;
    }

    // ---------------- Tabs, in a window that is too small for one page ----------------
    const TABS = {
        overview: ['Your stats, team and recent catches.', 'poke-ball'],
        stats: ['Your stats and special Pokémon.', 'nugget'],
        team: ['The Pokémon on your team.', 'great-ball'],
        recent: ['Your latest catches.', 'poke-ball'],
        badges: ['Your badges.', 'star-piece'],
    };
    const NARROW = matchMedia('(max-width: 760px)');  // As in profile.css
    const tab = name => $(`.px-tab[data-tab="${name}"]`);

    function openTab(name) {
        // A medium window shows everything except the badges in its Overview.
        const section = name === 'overview' ? 'stats' : name;
        const changed = $('.page').dataset.tab !== section;
        $('.page').dataset.tab = section;
        for (const button of $$('.px-tab')) {
            const isOpen = button.dataset.tab === section || (button.dataset.tab === 'overview' && section !== 'badges');
            if (isOpen) button.setAttribute('aria-current', 'true');
            else button.removeAttribute('aria-current');
        }
        const current = $$('.px-tab[aria-current]').find(isVisible);
        setTabStops($('.tabs'), current);
        if (document.activeElement.matches('.px-tab:not([aria-current])')) focusOn(current);
        if (changed) $('.content-scroll').scrollTop = 0;
        hintMore();
    }

    // Put everything on one page if it fits, and use tabs if not. This measures
    // the page, so it also holds for long names and for badges added later.
    function arrange() {
        const focused = state.hidden || document.activeElement;
        state.hidden = null;
        const scroller = $('.content-scroll');
        const {scrollTop} = scroller;
        const modes = document.body.classList;
        const before = [modes.contains('tabbed'), $('#stats-section').contains($('.friends'))].join();

        // A narrow window has no room for these under the trainer.
        const place = NARROW.matches ? $('#stats-section') : $('#trainer');
        if (!place.contains($('.friends'))) {
            place.append($('.friends'));
            $(NARROW.matches ? '.trainer-actions' : '.export').append($('#export-card'));
        }
        modes.remove('tabbed');
        const fits = scroller.scrollHeight <= scroller.clientHeight
            && [scroller, $('.pokemon')].every(box => box.scrollWidth <= box.clientWidth);
        modes.toggle('tabbed', NARROW.matches || !fits);
        scroller.scrollTop = scrollTop;
        hintMore();

        // In another layout, keep the player's place.
        if ([modes.contains('tabbed'), NARROW.matches].join() === before) return;
        const section = focused.closest('.page section')?.id.replace('-section', '');
        openTab(section || $('.page').dataset.tab);
        if (focused.matches('[data-stop]') && !focusOn(focused)) focusOn($$('.px-tab[aria-current]').find(isVisible));
    }

    // An arrow over the dialogue box says that the page goes on below it.
    function hintMore() {
        const {scrollHeight, scrollTop, clientHeight} = $('.content-scroll');
        $('#profile-help').classList.toggle('more', scrollHeight - scrollTop - clientHeight > 6);
    }

    // ---------------- Changing the name and sprite ----------------
    // Show a change at once, and take it back if it could not be saved. An answer
    // that comes after a newer change leaves that one alone.
    async function change(key, value, request, thanks) {
        const before = state.data[key];
        state.data[key] = value;
        render();
        let result = null;
        try { result = await request(); } catch { /* Reported below. */ }
        if (state.data[key] === value) {
            state.data[key] = result?.ok ? result[key] || value : before;
            render();
        }
        if (result?.ok) notice(thanks, '', state.data.sprite_url);
        else notice(result?.message || 'That could not be saved.', 'Nothing has changed.', '', {isError: true});
    }

    // Enter saves the name. Escape or a click elsewhere keeps the old one, so a
    // half-typed name is never saved.
    function startRename() {
        if (state.renaming || !state.data) return;
        state.renaming = true;
        clearNotice();
        const host = part('name');
        const input = node('input', 'px-field');
        input.type = 'text';
        input.maxLength = 24;
        input.value = state.data.name || '';
        input.setAttribute('aria-label', 'Trainer name');
        host.replaceChildren(input);
        input.focus();
        input.select();
        explain();

        const finish = (save, refocus) => {
            if (!state.renaming) return;
            const name = input.value.trim();
            if (save && !name) {
                input.setAttribute('aria-invalid', 'true');
                explain();
                return;
            }
            state.renaming = false;
            host.replaceChildren();
            render();
            if (refocus) focusOn(host.firstElementChild);
            if (save && name !== state.data.name) {
                change('name', name, () => trainer.setName(name), `You are now called ${name}.`);
            }
        };
        input.addEventListener('input', () => {
            input.removeAttribute('aria-invalid');
            explain();
        });
        input.addEventListener('blur', () => finish(false, false));
        input.addEventListener('keydown', event => {
            if (event.isComposing || !['Enter', 'Escape'].includes(event.key)) return;
            event.preventDefault();
            event.stopPropagation();
            finish(event.key === 'Enter', true);
        });
    }

    // ---------------- Exporting the trainer card ----------------
    const SHOW_OFF_BADGE = 32;  // As in badges_functions.py
    const GLOATS = ['Go gloat!', 'Make them jealous!', 'Time to show off!', 'Smell ya later!'];
    let gloat = Math.floor(Math.random() * GLOATS.length);

    async function exportCard() {
        if (state.exporting || !state.data) return;
        state.exporting = true;
        const button = $('#export-card');
        button.textContent = 'Exporting…';
        const card = cardOf(state.data);  // Before a live update can change it.
        let result = null;
        try {
            const images = await answer(trainer.getCardImages());
            const canvas = await window.drawTrainerCard(card, images);
            result = await answer(trainer.exportCard(canvas.toDataURL('image/png')));
        } catch (error) {
            console.error('The trainer card could not be exported', error);
        }
        button.textContent = 'Export card';
        state.exporting = false;
        if (!result?.ok) {
            notice(result?.message || 'The card could not be made. Please try again.', '', '', {isError: true});
            return;
        }
        gloat = (gloat + 1) % GLOATS.length;
        // Say only what worked.
        const done = result.copied ? 'Copied to your clipboard.' : 'Saved to your Pictures.';
        let detail = 'It is also in your Pictures, in the Ankimon folder.';
        if (result.new_badge) detail = `New secret badge: ${result.new_badge}!`;
        if (!result.saved) detail = 'It could not be saved to your Pictures.';
        if (!result.copied) detail = 'It could not be copied. Look in the Ankimon folder.';
        notice(`${done} ${GLOATS[gloat]}`, detail, `${SPRITES}/badges/${SHOW_OFF_BADGE}.png`, {time: 7000});
    }

    // Gives up if Anki does not answer, so that the button never stays busy.
    function answer(request) {
        return Promise.race([request, new Promise((_, reject) => { setTimeout(reject, 20000, new Error('No answer')); })]);
    }

    // What trainer-card.js draws
    function cardOf(data) {
        const {xp, next, level} = progress(data);
        const badges = data.badge_grid || [];
        const earned = badges.filter(badge => badge.unlocked);
        return {
            name: data.name || 'Trainer',
            league: data.league || 'Unranked',
            level: `Lv ${level}`,
            xp: part('xp').textContent,
            percent: next > 0 ? Math.min(100, (xp / next) * 100) : 0,
            stats: $$('.stats div').map(stat => [stat.querySelector('dd').textContent, stat.querySelector('dt').textContent]),
            trainer: data.sprite_url,
            partner: data.favorite?.sprite,
            team: (data.team || []).slice(0, TEAM_SIZE).map(pokemon => ({
                name: pokemon.n,
                shiny: !!pokemon.s,
                gift: !!pokemon.g,
                note: levelOf(pokemon),
                src: spriteOf(pokemon),
            })),
            badges: earned.map(badge => badge.sprite),
            badgeCount: `${badgeCount(badges)} badges`,
        };
    }

    // ---------------- Sprite chooser ----------------
    let opener = null;    // Gets the focus back when the chooser closes
    let spriteTiles = [];
    const filters = () => $$('.sprite-filters select');
    const chooserIsOpen = () => !$('#sprite-modal').classList.contains('hidden');

    function openChooser() {
        if (!chooserIsOpen()) opener = document.activeElement;
        $('#sprite-modal').classList.remove('hidden');
        $('.app-container').inert = true;
        clearFilters();
        if (state.sprites) return;
        fill($('#sprite-count'), 'Loading…');
        state.sprites = trainer?.getSprites().then(result => {
            buildChooser(result || {});
            filterSprites();
        });
    }

    function closeChooser() {
        if (!chooserIsOpen()) return;
        const modal = $('#sprite-modal');
        window.closePixelMenuIn?.(modal);
        modal.classList.add('hidden');
        $('.app-container').inert = false;
        // A live update can replace what opened the chooser.
        (opener?.isConnected ? opener : $('[data-action="sprite"]'))?.focus({preventScroll: true});
    }

    function buildChooser({sprites = [], categories = [], generations = [], genders = []}) {
        const choices = [categories.map(name => ({key: name, label: name})), generations, genders];
        filters().forEach((select, index) => {
            choices[index].forEach(({key, label}) => { node('option', '', select, label).value = key; });
            select.classList.toggle('hidden', !choices[index].length);
        });
        spriteTiles = sprites.map(sprite => {
            const element = node('button', 'px-tile sprite');
            picture(sprite.url, element);
            node('b', '', element, sprite.label);
            node('small', '', element, sprite.sublabel);
            element.sprite = sprite;
            element.words = `${sprite.label} ${sprite.name} ${sprite.sublabel}`.toLowerCase();
            element.addEventListener('click', () => chooseSprite(sprite));
            return element;
        });
        $('#sprite-grid').replaceChildren(...spriteTiles);
    }

    function clearFilters() {
        $('#sprite-search').value = '';
        filters().forEach(select => { select.value = 'all'; });
        if (spriteTiles.length) filterSprites();
        $('#sprite-search').focus();
    }

    const shownSprites = () => spriteTiles.filter(element => !element.classList.contains('hidden'));

    function filterSprites() {
        const words = $('#sprite-search').value.toLowerCase().split(/\s+/).filter(Boolean);
        const wanted = filters().map(select => select.value);
        for (const element of spriteTiles) {
            const {category, gen, gender, url} = element.sprite;
            const matches = [category, gen, gender].every((value, index) => ['all', value].includes(wanted[index]))
                && words.every(word => element.words.includes(word));
            element.classList.toggle('hidden', !matches);
            element.tabIndex = -1;
            element.classList.toggle('chosen', url === state.data.sprite_url);
            element.setAttribute('aria-pressed', String(url === state.data.sprite_url));
        }
        const shown = shownSprites();
        const current = shown.find(element => element.sprite.url === state.data.sprite_url);
        if (shown.length) (current || shown[0]).tabIndex = 0;
        fill($('#sprite-count'), `${number(shown.length)} ${shown.length === 1 ? 'sprite' : 'sprites'}`);
        $('#sprite-empty').classList.toggle('hidden', shown.length > 0);
        $('#sprite-grid').scrollTop = 0;
        if (shown.length === spriteTiles.length) current?.scrollIntoView({block: 'center'});
    }

    function chooseSprite(sprite) {
        closeChooser();
        if (sprite.url === state.data.sprite_url) return;
        change('sprite_url', sprite.url, () => trainer.setSprite(sprite.name), 'Looking good! Your new sprite is saved.');
    }

    // ---------------- Cursor and arrow keys ----------------
    // One cursor for the mouse and the keyboard. The last one used moves it.
    function moveCursor(target) {
        state.cursor = target;
        explain();
    }
    function focusOn(element) {
        if (!isVisible(element)) return false;
        element.focus({preventScroll: true});
        element.scrollIntoView({block: 'nearest'});
        return true;
    }

    // The closest stop in the direction of an arrow key. Left and Right only
    // look along the row, unless `anyRow` is set.
    function closest(from, key, stops, anyRow = false) {
        const vertical = key === 'ArrowUp' || key === 'ArrowDown';
        const forward = key === 'ArrowDown' || key === 'ArrowRight';
        const [near, far, low, high] = vertical ? ['top', 'bottom', 'left', 'right'] : ['left', 'right', 'top', 'bottom'];
        const a = from.getBoundingClientRect();
        let best = null;
        let shortest = Infinity;
        for (const stop of stops) {
            if (stop === from) continue;
            const b = stop.getBoundingClientRect();
            const ahead = forward ? b[near] - a[far] : a[near] - b[far];
            const aside = Math.max(0, b[low] - a[high], a[low] - b[high]);
            if (ahead < -6 || (!vertical && !anyRow && aside > 0)) continue;
            const offCenter = Math.abs(b[low] + b[high] - a[low] - a[high]) / 2;
            const distance = Math.max(0, ahead) + aside * 3 + offCenter * 0.15;
            if (distance < shortest) [best, shortest] = [stop, distance];
        }
        return best;
    }

    // The arrow keys work like a D-pad. In a wide window the trainer and the page
    // are two columns: Up and Down stay in one, Left and Right cross over.
    function pressArrow(key) {
        // Coming from elsewhere, the arrows go to the open tab.
        const stops = $$('.app-container [data-stop]:not(.px-tab), .px-tab[aria-current]').filter(isVisible);
        const from = isVisible(state.cursor) ? state.cursor : null;
        const top = stops.find(stop => !stop.closest('.sidebar'));
        if (!from) return focusOn(top);
        const column = stop => (NARROW.matches ? null : stop.closest('.sidebar'));
        if (from.matches('.px-tab') && (key === 'ArrowLeft' || key === 'ArrowRight')) {
            const tabs = $$('.px-tab').filter(isVisible);
            const next = tabs[tabs.indexOf(from) + (key === 'ArrowRight' ? 1 : -1)];
            if (next) openTab(next.dataset.tab);
            if (next || key === 'ArrowRight' || NARROW.matches) return focusOn(next || from);
        }
        const near = stops.filter(stop => column(stop) === column(from));
        const other = stops.filter(stop => column(stop) !== column(from));
        const across = () => (key === 'ArrowRight' && column(from) ? top : closest(from, key, other, true));
        const next = closest(from, key, near) || (key === 'ArrowLeft' || key === 'ArrowRight' ? across() : null);
        if (!next && key === 'ArrowUp') $('.content-scroll').scrollTop = 0;  // Shows the title above the first row.
        return focusOn(next || from);
    }

    function pressArrowInChooser(key, target) {
        if (target.matches('#sprite-search')) {
            return key === 'ArrowDown' ? focusOn(spriteTiles.find(element => element.tabIndex === 0)) : key === 'ArrowUp' && focusOn($('#sprite-cancel'));
        }
        if (target.matches('#sprite-cancel')) return key === 'ArrowDown' && focusOn($('#sprite-search'));
        if (!target.matches('.sprite')) return false;
        return focusOn(closest(target, key, shownSprites()) || (key === 'ArrowUp' ? $('#sprite-search') : target));
    }

    function onKeyDown(event) {
        if (event.defaultPrevented || event.isComposing || event.metaKey || event.ctrlKey || event.altKey
            || !$('#nav-menu').classList.contains('hidden') || $('dialog[open]')) return;
        const target = document.activeElement;
        const isArrow = event.key.startsWith('Arrow');
        if (event.repeat && target.matches('#export-card') && !isArrow) {
            event.preventDefault();  // One picture, however long Enter is held.
            return;
        }
        if (isArrow || event.key === 'Tab') document.body.classList.add('using-keys');
        if (chooserIsOpen()) {
            const [only, ...others] = shownSprites();
            if (event.key === 'Escape') closeChooser();
            else if (event.key === 'Enter' && target.matches('#sprite-search') && only && !others.length) chooseSprite(only.sprite);
            else if (!isArrow || !pressArrowInChooser(event.key, target)) return;
            event.preventDefault();
        } else if (isArrow && !target.matches('input, #nav-trigger')) {
            event.preventDefault();
            pressArrow(event.key);
        } else if (['Enter', ' '].includes(event.key) && target === document.body && state.cursor?.matches('button')) {
            // The mouse is on it, so it has the cursor but not the focus.
            event.preventDefault();
            state.cursor.click();
        }
    }

    // ---------------- Start ----------------
    const openTeam = () => nav?.openTeam?.();

    window.closeChooser = closeChooser;

    window.initializeProfile = function (data) {
        state.data = data || {};
        render();
        // The desktop menu can ask for a part of the page, even while the chooser
        // is open. A normal refresh has no action and leaves the view alone.
        const {action} = state.data;
        if (action === 'gift') {
            closeChooser();
            window.openGift();
        } else if (action) window.closeGift();
        if (action === 'sprite') openChooser();
        if (action !== 'badges' && action !== 'card') return;
        closeChooser();
        openTab(action === 'badges' ? 'badges' : 'stats');
        $('.content-scroll').scrollTop = 0;
        if (action === 'badges') $('#badges-section').scrollIntoView({block: 'nearest'});
    };

    // Pushed after a catch, a defeat, a cash reward or a level-up.
    window.liveRefreshProfile = function (data) {
        if (!data) return;
        state.data = data;
        render(true);
    };

    function wire() {
        const app = $('.app-container');
        hideIfMissing($('#profile-help img'));
        $$('[data-group]').forEach(group => setTabStops(group));
        openTab('stats');
        window.addEventListener('resize', arrange);
        document.fonts.ready.then(arrange);
        $('.content-scroll').addEventListener('scroll', hintMore);
        // Played once, not each time their tab opens.
        app.addEventListener('animationend', event => event.target.classList.remove('changed', 'just-caught'));
        document.addEventListener('pointermove', () => document.body.classList.remove('using-keys'));
        app.addEventListener('pointermove', event => {
            const target = event.target.closest('[data-help]');
            if (event.pointerType !== 'mouse' || !target || target === state.cursor) return;
            // The keyboard gives up its focus ring, so that there is one cursor.
            if (document.activeElement.matches('[data-stop]')) document.activeElement.blur();
            moveCursor(target);
        });
        app.addEventListener('focusin', event => {
            const target = event.target.closest('[data-help]');
            if (!target) return;
            const group = target.closest('[data-group]');
            if (group) setTabStops(group, target);
            if (target !== state.cursor) clearNotice();
            moveCursor(target);
        });
        app.addEventListener('focusout', event => {
            state.hidden = isVisible(event.target) ? null : event.target;
        });
        app.addEventListener('click', event => {
            const target = event.target.closest('button');
            if (!target || target.closest('.sidebar-header')) return;
            if (target.matches('.portrait, [data-action="sprite"]')) openChooser();
            else if (target.matches('.trainer-name, [data-action="rename"]')) startRename();
            else if (target.matches('[data-action="team"], [data-part="team"] *')) openTeam();
            else if (target.matches('.px-tab')) openTab(target.dataset.tab);
            else if (target.matches('#export-card')) exportCard();
        });

        $('#sprite-grid').addEventListener('focusin', event => {
            spriteTiles.forEach(element => { element.tabIndex = element === event.target ? 0 : -1; });
        });
        $('#sprite-search').addEventListener('input', filterSprites);
        filters().forEach(select => select.addEventListener('change', filterSprites));
        $('#sprite-clear').addEventListener('click', clearFilters);
        $('#sprite-cancel').addEventListener('click', closeChooser);
        $('#sprite-modal').addEventListener('click', event => {
            if (event.target === event.currentTarget) closeChooser();
        });
        document.addEventListener('keydown', onKeyDown);
    }

    document.addEventListener('DOMContentLoaded', () => {
        wire();
        if (typeof qt === 'undefined' || !qt.webChannelTransport) return;
        new QWebChannel(qt.webChannelTransport, channel => {
            trainer = channel.objects?.trainer;
            nav = channel.objects?.nav;
            window.trainer = trainer;
            window.connectGift(channel.objects?.gift);
            window.nav = nav;
            // The menu shares this channel. See ankimon_items_web/nav-switcher.js.
            window.wireNavSwitcher?.(nav);
            trainer?.getProfile?.().then(window.initializeProfile);
        });
    });
})();
