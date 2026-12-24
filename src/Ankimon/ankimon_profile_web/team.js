// Team editor: six slots, the XP Share holder and the rotation.
//
// It works like the party screen in the games. Choosing a Pokémon opens a menu
// of commands on its tile. An empty slot opens the picker.
//
// The page opens with the current team only. The roster loads the first time a
// picker opens. Edits stay on the page, marked with a pencil, until Save Team.
// The XP Share mode, the rotation and the sprite style are saved right away.

(function () {
    'use strict';

    const FALLBACK = '../user_files/sprites/front_default/0.png';
    const PICKER_LIMIT = 200;
    const TIP_DELAY = 1000;  // Long enough not to open while the mouse is passing

    const state = {
        team: [],              // One Pokémon or null for each slot
        xpShare: null,         // The holder, who may be outside the team
        saved: { team: [], xpShare: null, ids: [] },  // ids: as stored, also those that cannot be shown
        outdated: false,       // The stored team changed under the edits on the page
        loadFailed: false,     // The team could not be read, so nothing may be saved
        messages: {},          // What to say about those two; the text is in profile_data.py
        activeId: null,        // The Pokémon in battle
        wholeTeamXp: false,    // ORAS mode: everyone gets XP, so the holder is ignored
        rotation: 3,           // The rotation key steps through this many members
        rotationKey: '9',
        spriteMode: 'static',
        roster: null,          // null until it is loaded
        tab: 'party',
        foe: null,             // The type to meet in Matchups, or null for the team's best
        picker: null,          // { slot } or { xpShare: true } while the picker is open
        type: 'all',
        sort: 'cp',
        cursor: null,          // data-part of the part under the cursor
        returnTo: null,        // Id of the part that opened the pop-up on screen
    };
    let bridge = null;

    // ---------------- Text and pictures ----------------
    // Animations not named after our ids; same list as _GIF_NAMES in sprite_functions.py.
    const GIF_NAMES = { 925: "925-four", 10257: "925", 10255: "982-threesegment" };

    // The sprites of Ankimon's own forms ship with it; same rule as in sprite_functions.py.
    const spriteRoot = (id) => id > 20000 ? '../addon_sprites/pokemon' : '../user_files/sprites';

    function spriteUrl(stub, mode = state.spriteMode) {
        if (!stub) return FALLBACK;
        let base = stub.sprite;
        if (!base) {
            const isShiny = !!stub.s;
            const id = stub.p;
            if (!id) return FALLBACK;
            if (mode === 'animated') {
                return isShiny
                    ? `${spriteRoot(id)}/front_default_gif/shiny/${GIF_NAMES[id] || id}.gif`
                    : `${spriteRoot(id)}/front_default_gif/${GIF_NAMES[id] || id}.gif`;
            }
            return isShiny
                ? `${spriteRoot(id)}/front_default/shiny/${id}.png`
                : `${spriteRoot(id)}/front_default/${id}.png`;
        }
        if (mode === 'animated') {
            return base.replace('/front_default/', '/front_default_gif/')
                .replace(/([^/]+)\.png$/, (_, name) => `${GIF_NAMES[name] || name}.gif`);
        }
        return base;
    }

    // Attributes for an <img> of spriteUrl(stub): a missing animation shows the
    // static sprite, and a missing static sprite the placeholder. The static URL
    // is kept because GIF_NAMES makes it impossible to derive from the animated one.
    function spriteFallback(stub) {
        const still = state.spriteMode === 'animated' ? spriteUrl(stub, 'static') : FALLBACK;
        return `data-still="${esc(still)}" onerror="const still = this.dataset.still; this.dataset.still = '${FALLBACK}'; if (still === '${FALLBACK}') this.onerror = null; this.src = still;"`;
    }

    // Used for text and for quoted HTML attributes, so quotes are escaped too.
    function esc(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, (char) => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;',
        })[char]);
    }
    function num(n) { return (Number(n) || 0).toLocaleString(); }
    const $ = (id) => document.getElementById(id);
    const sameId = (a, b) => String(a?.id ?? '') === String(b?.id ?? '');

    // The name is always beside the picture, so the picture needs no text.
    const sprite = (m) => `<img class="sprite" src="${esc(spriteUrl(m))}" alt="" loading="lazy" ${spriteFallback(m)}>`;
    const itemIcon = (name) => `<img class="item" src="../user_files/sprites/items/${name}.png" alt="">`;
    const nameOf = (m) => (m.s ? `<span class="px-shiny" data-tip="Shiny"><span class="sr-only">Shiny </span>${esc(m.n)}</span>` : esc(m.n));
    // A sentence can have a name in it. The mark on both sides of a shiny one says what goes in foil.
    const MARK = '\uE000';
    const nameIn = (m) => (m.s ? MARK + m.n + MARK : m.n);
    function say(box, text) {
        const [before, name, after] = text.split(MARK);
        const html = name ? esc(before) + nameOf({ n: name, s: 1 }) + esc(after) : esc(text);
        if (box.said !== html) box.innerHTML = box.said = html;  // The same text again would start its glint over.
    }
    const typeColor = (type) => `var(--type-${(TYPES.includes(type) ? type : 'Normal').toLowerCase()})`;
    const typeLabel = (type, label) => `<span class="px-type${DARK_TYPES.includes(type) ? ' light' : ''}" style="--type: ${typeColor(type)}">${esc(label || type)}</span>`;
    const typeLabels = (m) => (m.types || []).map((type, i) => typeLabel(type, m.ti?.[i])).join('');
    const cpOf = (m) => (m.cp ? num(m.cp) : '—');
    const numbers = (m) => `<span class="numbers"><span>Lv <b>${esc(m.l)}</b></span> <span>CP <b>${cpOf(m)}</b></span></span>`;

    // ---------------- Type matchups ----------------
    // Attacking type -> defending type, without the 1x cells. This is the Gen 6+
    // chart. addon_files/eff_chart.json has older values for a rough battle
    // estimate, so the two must stay separate.
    const TYPES = [
        'Normal', 'Fire', 'Water', 'Electric', 'Grass', 'Ice', 'Fighting', 'Poison',
        'Ground', 'Flying', 'Psychic', 'Bug', 'Rock', 'Ghost', 'Dragon', 'Dark', 'Steel', 'Fairy',
    ];
    const DARK_TYPES = ['Fighting', 'Poison', 'Ghost', 'Dragon', 'Dark'];  // Their labels need light text.
    const TYPE_FX = {
        Normal: { Rock: .5, Ghost: 0, Steel: .5 },
        Fire: { Fire: .5, Water: .5, Grass: 2, Ice: 2, Bug: 2, Rock: .5, Dragon: .5, Steel: 2 },
        Water: { Fire: 2, Water: .5, Grass: .5, Ground: 2, Rock: 2, Dragon: .5 },
        Electric: { Water: 2, Electric: .5, Grass: .5, Ground: 0, Flying: 2, Dragon: .5 },
        Grass: { Fire: .5, Water: 2, Grass: .5, Poison: .5, Ground: 2, Flying: .5, Bug: .5, Rock: 2, Dragon: .5, Steel: .5 },
        Ice: { Fire: .5, Water: .5, Grass: 2, Ice: .5, Ground: 2, Flying: 2, Dragon: 2, Steel: .5 },
        Fighting: { Normal: 2, Ice: 2, Poison: .5, Flying: .5, Psychic: .5, Bug: .5, Rock: 2, Ghost: 0, Dark: 2, Steel: 2, Fairy: .5 },
        Poison: { Grass: 2, Poison: .5, Ground: .5, Rock: .5, Ghost: .5, Steel: 0, Fairy: 2 },
        Ground: { Fire: 2, Electric: 2, Grass: .5, Poison: 2, Flying: 0, Bug: .5, Rock: 2, Steel: 2 },
        Flying: { Electric: .5, Grass: 2, Fighting: 2, Bug: 2, Rock: .5, Steel: .5 },
        Psychic: { Fighting: 2, Poison: 2, Psychic: .5, Dark: 0, Steel: .5 },
        Bug: { Fire: .5, Grass: 2, Fighting: .5, Poison: .5, Flying: .5, Psychic: 2, Ghost: .5, Dark: 2, Steel: .5, Fairy: .5 },
        Rock: { Fire: 2, Ice: 2, Fighting: .5, Ground: .5, Flying: 2, Bug: 2, Steel: .5 },
        Ghost: { Normal: 0, Psychic: 2, Ghost: 2, Dark: .5 },
        Dragon: { Dragon: 2, Steel: .5, Fairy: 0 },
        Dark: { Fighting: .5, Psychic: 2, Ghost: 2, Dark: .5, Fairy: .5 },
        Steel: { Fire: .5, Water: .5, Electric: .5, Ice: 2, Rock: 2, Steel: .5, Fairy: 2 },
        Fairy: { Fire: .5, Fighting: 2, Poison: .5, Dragon: 2, Dark: 2, Steel: .5 },
    };
    const damage = (attack, defense) => defense.reduce((total, type) => total * (TYPE_FX[attack]?.[type] ?? 1), 1);

    // The wild Pokémon is a shadow, so any will do that has this type and no other.
    const WILD = {
        Normal: 143, Fire: 59, Water: 160, Electric: 181, Grass: 254, Ice: 471, Fighting: 68, Poison: 24,
        Ground: 383, Flying: 641, Psychic: 150, Bug: 127, Rock: 377, Ghost: 477, Dragon: 612, Dark: 571, Steel: 379, Fairy: 700,
    };
    const TAKES = { 0: 'Takes none', 0.25: 'Takes 1/4', 0.5: 'Takes half', 2: 'Takes double', 4: 'Takes 4x' };
    const fighters = () => state.team.filter((m) => m?.types?.length);

    // How high a member stands against a type. 0 and 1 are in the flood, 2 is just
    // above it, and each of hitting hard and taking less is one step more.
    function matchup(m, type) {
        const strong = m.types.some((own) => damage(own, [type]) > 1);
        const takes = damage(type, m.types);
        return { strong, takes, height: takes > 2 ? 0 : takes > 1 ? 1 : 2 + strong + (takes < 1) };
    }

    // The arenas, from the one where the team stands highest to the one where it sinks
    // deepest. Equal ones keep the order of the type chart.
    function arenas() {
        const score = (type) => fighters().reduce((total, m) => total + matchup(m, type).height - 2, 0);
        return [...TYPES].sort((a, b) => score(b) - score(a));
    }
    const currentFoe = () => state.foe || arenas()[0];

    // ---------------- What each slot is doing ----------------
    // Saving closes gaps, so the rotation counts members and not slots.
    function rotationPlace(slot) {
        const members = state.team.filter(Boolean);
        const size = Math.min(state.rotation, members.length);
        const place = state.team[slot] ? members.indexOf(state.team[slot]) + 1 : 0;
        return size > 1 && place <= size ? place : 0;
    }
    const isActive = (m) => !!m && String(m.id) === String(state.activeId);
    const getsXpShare = (m) => !!m && (state.wholeTeamXp || sameId(m, state.xpShare));

    // ---------------- Editing ----------------
    const slotChanged = (slot) => !sameId(state.team[slot], state.saved.team[slot]);
    const xpShareChanged = () => !sameId(state.xpShare, state.saved.xpShare);
    const changeCount = () => state.team.filter((_, slot) => slotChanged(slot)).length + (xpShareChanged() ? 1 : 0);

    function setSlot(slot, m) {
        state.team = state.team.map((old, i) => (i === slot ? m && { ...m } : old));
        render();
        if (!m || !bridge?.getMemberStats) return;
        // The roster can hold an older CP, so ask for the current one.
        bridge.getMemberStats(String(m.id)).then((stats) => {
            const current = state.team[slot];
            if (!stats || !sameId(current, m)) return;
            if (stats.cp != null) current.cp = stats.cp;
            current.types = stats.types || current.types;
            current.ti = stats.ti || current.ti;
            render();
        });
    }

    function setXpShare(m) {
        state.xpShare = m && { ...m };
        render();
    }

    function discard() {
        const reload = state.outdated || state.loadFailed;
        state.team = state.saved.team;
        state.xpShare = state.saved.xpShare;
        render();
        // What the page started from is not what is stored any more.
        if (!reload) return;
        const { team, xpShare, saved } = state;
        bridge?.getTeam?.().then((data) => {
            // An edit made while the answer was on its way stays, and so does the notice.
            if (state.team === team && state.xpShare === xpShare && state.saved === saved) load(data);
        });
    }

    // One save at a time. An edit made while it runs stays marked as unsaved.
    let saving = null;
    function save() {
        saving ||= store().finally(() => { saving = null; });
        return saving;
    }

    // The last team that the Pokémon PC sent, to compare with after a save.
    let pushed = null;
    let unread = false;  // That team could not be read

    async function store() {
        if (state.loadFailed) {
            toast(state.messages.loadFailed, true);
            return false;
        }
        if (!changeCount()) return true;
        const { team, xpShare, saved } = state;
        const members = team.filter(Boolean);
        const before = pushed;
        const result = bridge?.saveTeam
            // The third argument is for a future picker of the active Pokémon.
            // The fourth is the team these edits started from: a save over a newer one is refused.
            ? await bridge.saveTeam(JSON.stringify(members.map((m) => String(m.id))), String(xpShare?.id ?? ''), '', JSON.stringify(saved.ids))
            : { ok: true };
        if (!result?.ok) {
            if (result?.stale && state.saved === saved) {
                state.outdated = true;
                unread = false;
                render();
            }
            toast(result?.message || 'Your team was not saved.', true);
            return false;
        }
        if (state.saved !== saved) return true;  // The shell sent newer data in the meantime.
        // What was stored is the team without gaps, and without a Pokémon released in
        // the meantime. Keep any edit made since.
        const ids = result.team_ids?.map(String) ?? members.map((m) => String(m.id));
        const kept = ids.map((id) => members.find((m) => String(m.id) === id)).filter(Boolean);
        const stored = team.map((_, slot) => kept[slot] || null);
        const holder = result.xp_share === null ? null : xpShare;
        if (state.team === team) state.team = stored;
        if (state.xpShare === xpShare) state.xpShare = holder;
        state.saved = { team: stored, xpShare: holder, ids };
        // A change that arrived while this save was running still counts.
        state.outdated = pushed !== before && !sameIds(pushed, ids);
        render();
        if (kept.length < members.length) toast('A Pokémon that is no longer in your collection was left out.', true);
        if (!changeCount()) $('save-btn').textContent = 'Saved';
        // Nothing to keep here, so follow the change that came in.
        if (state.outdated && !changeCount()) {
            bridge?.getTeam?.().then((data) => {
                if (changeCount()) return;  // Edited in the meantime; Reload is still there.
                closePicker();
                load(data);
            });
        }
        return true;
    }

    function setRotation(count) {
        state.rotation = count;
        bridge?.saveCycleCount?.(count);
        render();
    }

    // The same setting as XP Share in Settings.
    function setWholeTeamXp(on) {
        state.wholeTeamXp = on;
        bridge?.saveXpShareMode?.(on ? 'oras' : 'classic');
        render();
    }

    function setSpriteMode(mode) {
        state.spriteMode = mode;
        bridge?.saveSpriteMode?.(mode);
        render();
        if (state.picker) renderRoster();
    }

    // ---------------- Cursor ----------------
    // One part has the gold cursor, for the mouse and the keyboard alike.
    function setCursor(name) {
        state.cursor = name;
        for (const part of document.querySelectorAll('[data-part]')) {
            part.classList.toggle('current', part.dataset.part === name);
        }
    }

    // ---------------- Tips ----------------
    // The page draws these, because the system would draw a title attribute its own way.
    const tip = (id, text) => { $(id).closest('[data-tip]').dataset.tip = text; };
    let tipped = null;  // The part whose tip is open, or opens in a moment
    let tipTimer = null;

    function tipFor(part) {
        if (part === tipped) return;
        clearTimeout(tipTimer);
        tipped = part;
        $('tip').classList.add('hidden');
        if (part) tipTimer = setTimeout(openTip, TIP_DELAY);
    }

    // As wide as its longest line, so that both sides have the same space.
    function fitTip(box) {
        box.style.width = '';
        const words = document.createRange();
        words.selectNodeContents(box);
        const { left, width } = words.getBoundingClientRect();
        box.style.width = `${Math.ceil(width + 2 * (left - box.getBoundingClientRect().left))}px`;
    }

    // Above the part, or below it when there is no room.
    function openTip() {
        if (!tipped?.isConnected) return tipFor(null);
        const box = $('tip');
        say(box, tipped.dataset.tip);
        box.classList.remove('hidden');
        fitTip(box);
        const part = tipped.getBoundingClientRect();
        const { width, height } = box.getBoundingClientRect();
        const left = (part.left + part.right - width) / 2;
        const top = part.top - height - 6;
        box.style.left = `${Math.round(Math.max(8, Math.min(left, innerWidth - width - 8)))}px`;
        box.style.top = `${Math.round(top >= 8 ? top : part.bottom + 6)}px`;
    }

    // ---------------- Page ----------------
    function slotTile(slot) {
        const m = state.team[slot];
        const id = `slot-${slot}`;
        const own = TYPES.find((type) => type === m?.types?.[0]);  // For the ground under the sprite
        const attributes = `${own ? `style="--ground: var(--type-${own.toLowerCase()})" ` : ''}class="slot px-tile${slotChanged(slot) ? ' dirty' : ''}" id="${id}" data-part="${id}" data-act="slot" data-slot="${slot}"`;
        if (!m) {
            return `
                <button ${attributes} aria-haspopup="dialog">
                    <span class="slot-number">${slot + 1}</span>
                    <span class="plus" aria-hidden="true"></span>
                    <span class="px-name">Add Pokémon</span>
                </button>`;
        }
        return `
            <button ${attributes} aria-haspopup="menu" aria-expanded="${menu?.opener === id}">
                <span class="slot-number">${slot + 1}</span>
                ${sprite(m)}
                <span class="slot-text">
                    <span class="px-name"><span>${nameOf(m)}</span></span>
                    ${numbers(m)}
                    <span class="types">${typeLabels(m)}</span>
                </span>
                <span class="states">
                    ${isActive(m) ? '<span class="px-tag on">In battle</span>' : ''}
                    ${rotationPlace(slot) ? '<span class="px-tag">Rotation</span>' : ''}
                    ${getsXpShare(m) ? '<span class="px-tag">XP Share</span>' : ''}
                </span>
            </button>`;
    }

    function renderSummary() {
        const members = state.team.filter(Boolean);
        const sum = (key) => members.reduce((total, m) => total + (Number(m[key]) || 0), 0);
        $('team-count').textContent = `${members.length}/${state.team.length}`;
        $('team-level').textContent = members.length ? Math.round(sum('l') / members.length) : '—';
        $('team-cp').textContent = members.length ? num(sum('cp')) : '—';

        const holder = state.wholeTeamXp ? null : state.xpShare;
        const mode = state.wholeTeamXp ? 'ORAS' : 'Classic';
        $('xp-share-mode').querySelector('.choice').textContent = mode;
        $('xp-share-mode').setAttribute('aria-label', `XP Share: ${mode}`);
        tip('xp-share-mode', state.wholeTeamXp
            ? 'Your whole team gets full XP. Classic shares it with one holder.'
            : 'The holder gets half of the XP from each battle. ORAS gives your whole team full XP.');
        $('holder').classList.toggle('dirty', xpShareChanged());
        $('holder').classList.toggle('read-only', state.wholeTeamXp);
        $('xp-share').setAttribute('aria-disabled', state.wholeTeamXp);
        tip('xp-share', state.wholeTeamXp
            ? 'Set XP Share to Classic to choose one holder.'
            : `${holder?.l ? `${nameIn(holder)} is Lv ${holder.l}. ` : ''}The holder can be any Pokémon you own.`);
        $('xp-share').innerHTML = `${holder ? sprite(holder) : itemIcon('max-revive')}<span>${holder ? nameOf(holder) : state.wholeTeamXp ? 'Whole team' : 'Nobody'}</span>`;
        $('rotation').value = String(state.rotation);
        const key = state.rotationKey;
        if (!key) tip('rotation', 'To switch Pokémon while reviewing, give Next a key in Settings → Shortcuts.');
        else tip('rotation', state.rotation > 1
            ? `Press ${key} while reviewing to send out the next of your first ${state.rotation} Pokémon.`
            : `The ${key} key does not switch Pokémon.`);
    }

    // The arena: the wild type on the left and the team on the rocks beside it. Each
    // choice below it shows the same rocks, small.
    function renderMatchups() {
        const team = fighters();
        $('fighters').innerHTML = team.map((m) => `
            <li class="fighter">
                <span class="rock px-notch"></span>
                ${sprite(m)}
                <span class="caption"><b><span>${nameOf(m)}</span></b><span class="signs"></span></span>
            </li>`).join('') || '<li class="fighter"><span class="caption"><b>Add&nbsp;a&nbsp;Pokémon&nbsp;first</b></span></li>';
        $('foes').innerHTML = arenas().map((type) => {
            const all = team.map((m) => matchup(m, type));
            const count = (test) => all.filter(test).length;
            return `
                <button class="foe px-tile" id="foe-${type}" role="radio" data-act="foe" data-foe="${type}"
                    aria-label="${type}: ${count((x) => x.strong)} strong, ${count((x) => x.takes > 1)} weak, ${count((x) => x.takes < 1)} resist">
                    ${typeLabel(type)}
                    <span class="rocks">${all.map((x) => `<i data-height="${x.height}"></i>`).join('')}</span>
                </button>`;
        }).join('');
        showFoe();
    }

    function showFoe() {
        const foe = currentFoe();
        const team = fighters().map((m) => matchup(m, foe));
        const signs = (all) => all.filter(Boolean).map((sign) => `<span>${sign}</span>`).join('');
        $('stage').style.setProperty('--type', typeColor(foe));
        $('wild').innerHTML = `
            <img class="sprite" src="${esc(spriteUrl({ p: WILD[foe] }, 'static'))}" alt="" ${spriteFallback({ p: WILD[foe] })}>
            ${typeLabel(foe)}
            <span class="signs">${signs([
                team.length && !team.some((x) => x.strong) && 'Nobody hits hard',
                team.length && !team.some((x) => x.takes < 1) && 'Nobody resists',
            ])}</span>`;
        team.forEach(({ strong, takes, height }, i) => {
            const fighter = $('fighters').children[i];
            fighter.dataset.height = height;
            fighter.querySelector('.signs').innerHTML = signs([strong && 'Hits hard', TAKES[takes]]);
        });
        for (const button of $('foes').children) {
            const chosen = button.dataset.foe === foe;
            button.classList.toggle('chosen', chosen);
            button.setAttribute('aria-checked', chosen);
            button.tabIndex = chosen ? 0 : -1;
        }
    }

    let notice = '';
    function renderNotice() {
        const text = state.loadFailed || (state.outdated && unread) ? state.messages.loadFailed
            : state.outdated ? state.messages.stale : '';
        if (text === notice) return;  // Or a screen reader would read it out after every edit.
        notice = text;
        $('team-notice').classList.toggle('hidden', !text);
        $('team-notice').innerHTML = esc(text).replace('TEAM page', `${itemIcon('great-ball')}TEAM page`);
    }

    function render() {
        const focused = document.activeElement;
        const keyboard = focused.matches(':focus-visible');
        $('team-grid').innerHTML = state.team.map((_, slot) => slotTile(slot)).join('');
        renderSummary();
        renderMatchups();

        const changes = changeCount();
        $('save-btn').disabled = !changes || state.loadFailed;
        $('save-btn').textContent = changes ? `Save Team (${changes})` : 'Save Team';
        $('discard-btn').classList.toggle('hidden', !changes && !state.outdated && !state.loadFailed);
        $('discard-btn').textContent = state.outdated || state.loadFailed ? 'Reload' : 'Discard';
        $('save-status').textContent = changes ? `${changes} unsaved` : 'All saved';
        renderNotice();

        const animated = state.spriteMode === 'animated';
        $('animated').setAttribute('aria-checked', animated);
        $('animated').firstElementChild.textContent = animated ? 'On' : 'Off';

        setCursor(state.cursor);
        // The tiles are new elements, so put the keyboard back where it was. Save Team
        // and Discard can be gone now, and then the open tab beside them takes over.
        if (!focused.isConnected) $(focused.id)?.focus({ preventScroll: true });
        else if (keyboard && (focused.disabled || !focused.checkVisibility())) $('top-bar').querySelector('[aria-current="true"]').focus();
    }

    function openTab(tab) {
        state.tab = tab;
        for (const button of document.querySelectorAll('[data-tab]')) {
            button.setAttribute('aria-current', button.dataset.tab === tab);
            $(button.dataset.tab).classList.toggle('hidden', button.dataset.tab !== tab);
        }
    }

    // ---------------- Menu ----------------
    // One menu shows the commands for a Pokémon and the choices of a dropdown. The
    // system would draw its own list for a <select>.
    let menu = null;  // { opener, items } while it is open. opener is an id.

    function openMenu(opener, label, items) {
        tipFor(null);
        menu = { opener, items };
        const from = $(opener);
        from.setAttribute('aria-expanded', 'true');
        const box = $('menu');
        box.setAttribute('aria-label', label);
        box.replaceChildren(...items.map(({ text, chosen }, index) => {
            const item = document.createElement('button');
            item.className = 'px-nav';
            item.textContent = text;
            item.dataset.act = 'menu';
            item.dataset.index = index;
            item.setAttribute('role', 'menuitem');
            if (chosen) item.setAttribute('aria-current', 'true');
            return item;
        }));
        box.classList.remove('hidden');

        // On the right of a tile, or below a field. Above the field if there is no room.
        const field = from.getBoundingClientRect();
        const onTile = from.matches('.slot');
        box.style.minWidth = onTile ? '' : `${field.width}px`;
        const { width, height } = box.getBoundingClientRect();
        const below = field.bottom + 4;
        const left = onTile ? field.right - width - 10 : field.left;
        const top = onTile ? (field.top + field.bottom - height) / 2 : below + height <= innerHeight - 8 ? below : field.top - height - 4;
        box.style.left = `${Math.round(Math.max(8, Math.min(left, innerWidth - width - 8)))}px`;
        box.style.top = `${Math.round(Math.max(8, Math.min(top, innerHeight - height - 8)))}px`;
        (box.querySelector('[aria-current]') || box.firstElementChild).focus();
    }

    function closeMenu() {
        if (!menu) return;
        const opener = $(menu.opener);
        menu = null;
        $('menu').classList.add('hidden');
        opener.setAttribute('aria-expanded', 'false');
        opener.focus({ preventScroll: true });
    }

    function openCommands(slot) {
        const m = state.team[slot];
        const shares = sameId(m, state.xpShare);
        const share = { text: shares ? 'Stop XP Share' : 'Give XP Share', run: () => setXpShare(shares ? null : m) };
        $(`slot-${slot}`).scrollIntoView({ block: 'nearest' });
        openMenu(`slot-${slot}`, m.n, [
            { text: 'Switch', run: () => openPicker({ slot }) },
            ...(state.wholeTeamXp ? [] : [share]),
            { text: 'Remove', run: () => setSlot(slot, null) },
            { text: 'Back' },
        ]);
    }

    function openList(select) {
        openMenu(select.id, select.getAttribute('aria-label') || $(select.getAttribute('aria-labelledby')).textContent, [...select.options].map((option) => ({
            text: option.text,
            chosen: option.selected,
            run: () => {
                if (option.selected) return;
                select.value = option.value;
                select.dispatchEvent(new Event('change'));
            },
        })));
    }

    function onMenuKey(event) {
        if (event.metaKey || event.ctrlKey || event.altKey) return;
        const items = [...$('menu').children];
        const at = items.indexOf(document.activeElement);
        const typed = event.key.length === 1 && event.key !== ' ' && event.key.toLowerCase();
        const next = {
            ArrowDown: items[(at + 1) % items.length],
            ArrowUp: items.at(at - 1),
            Home: items[0],
            End: items.at(-1),
        }[event.key] || (typed && [...items.slice(at + 1), ...items].find((item) => item.textContent.toLowerCase().startsWith(typed)));
        if (event.key === 'Enter' || event.key === ' ') return;  // The button does it.
        event.preventDefault();
        if (event.key === 'Escape' || event.key === 'Tab') closeMenu();
        else next?.focus();
    }

    // ---------------- Picker ----------------
    async function openPicker(target) {
        state.picker = target;
        state.returnTo = document.activeElement.id || (target.xpShare ? 'xp-share' : `slot-${target.slot}`);
        state.sort = 'cp';
        clearFilters();
        $('picker-title').textContent = target.xpShare ? 'Choose who gets XP Share' : `Choose a Pokémon for slot ${target.slot + 1}`;
        say($('picker-help'), '');
        $('picker').classList.remove('hidden');
        $('page').inert = true;
        $('picker-search').focus();
        await loadRoster(target);
    }

    async function loadRoster(target) {
        if (!state.roster) {
            const loaded = await bridge?.getRoster?.();
            if (state.picker !== target) return;  // Closed or changed in the meantime
            state.roster = loaded?.choices || [];
        }
        const present = TYPES.filter((type) => state.roster.some((m) => m.types?.includes(type)));
        $('picker-type').replaceChildren(new Option('All types', 'all'), ...present.map((type) => new Option(type, type)));
        if (!present.includes(state.type)) state.type = 'all';
        $('picker-type').value = state.type;
        renderRoster();
    }

    function closePicker() {
        if (!state.picker) return;
        state.picker = null;
        $('picker').classList.add('hidden');
        $('page').inert = false;
        $(state.returnTo).focus({ preventScroll: true });
    }

    function clearFilters() {
        $('picker-search').value = '';
        $('picker-type').value = state.type = 'all';
        renderRoster();
    }

    // Why a Pokémon cannot be picked, or '' if it can.
    function refusal(m) {
        const slot = state.picker?.xpShare ? -1 : state.team.findIndex((other) => other && sameId(other, m));
        return slot < 0 ? '' : slot === state.picker.slot
            ? `${m.n} is already in this slot.`
            : `${m.n} is already in slot ${slot + 1}.`;
    }

    function renderRoster() {
        if (!state.roster) {
            $('roster').innerHTML = '<p class="note">Loading…</p>';
            $('picker-count').textContent = '';
            $('picker-empty').classList.add('hidden');
            return;
        }
        const query = $('picker-search').value.trim().toLowerCase();
        const byName = (a, b) => (a.n || '').localeCompare(b.n || '');
        const orders = { cp: (a, b) => (b.cp || 0) - (a.cp || 0) || byName(a, b), level: (a, b) => (b.l || 0) - (a.l || 0) || byName(a, b), name: byName };
        const found = state.roster
            .filter((m) => (state.type === 'all' || m.types?.includes(state.type)) && (m.n || '').toLowerCase().includes(query))
            .sort(orders[state.sort]);
        $('picker-sort').value = state.sort;
        $('picker-count').innerHTML = `<b>${num(found.length)}</b> Pokémon`;

        const nobody = state.picker.xpShare ? `
            <button class="pick px-tile${state.xpShare ? '' : ' chosen'}" data-act="choose" data-id="" data-pick="Nobody gets XP Share. The Pokémon in battle keeps all of the XP.">
                ${itemIcon('max-revive')}<b>Nobody</b>${state.xpShare ? '' : '<span class="px-tag">Now</span>'}
            </button>` : '';
        $('roster').innerHTML = nobody + found.slice(0, PICKER_LIMIT).map((m) => {
            const refused = refusal(m);
            const chosen = state.picker.xpShare && sameId(m, state.xpShare);
            const slot = state.team.findIndex((other) => other && sameId(other, m));
            const tag = chosen ? 'Now' : slot >= 0 ? `Slot ${slot + 1}` : '';
            return `
                <button class="pick px-tile${chosen ? ' chosen' : ''}" data-act="choose" data-id="${esc(m.id)}" aria-disabled="${!!refused}"
                    data-pick="${esc(refused || (state.picker.xpShare ? `Give ${nameIn(m)} half of the XP from each battle.` : `Put ${nameIn(m)} in slot ${state.picker.slot + 1}.`))}">
                    ${sprite(m)}<b>${nameOf(m)}</b>
                    ${numbers(m)}
                    <span class="types">${typeLabels(m)}</span>
                    ${tag ? `<span class="px-tag">${tag}</span>` : ''}
                </button>`;
        }).join('') + (found.length > PICKER_LIMIT ? `<p class="note">The first ${PICKER_LIMIT} of ${num(found.length)}. Search or pick a type to see the rest.</p>` : '');
        $('picker-empty').classList.toggle('hidden', found.length > 0);
        $('roster').parentElement.scrollTop = 0;
    }

    function choose(id) {
        const m = state.roster.find((other) => String(other.id) === id) || null;
        if (m && refusal(m)) return;
        const { slot, xpShare } = state.picker;
        closePicker();
        if (xpShare) setXpShare(m);
        else setSlot(slot, m);
    }

    // ---------------- Leaving with unsaved changes ----------------
    let leave = null;

    function closeUnsaved() {
        if (!leave) return;
        leave = null;
        $('unsaved').classList.add('hidden');
        $('page').inert = false;
        $(state.returnTo).focus({ preventScroll: true });
    }

    // The shell's menu calls this first. true means that this page will go on.
    window.navBeforeLeave = (proceed) => {
        const changes = changeCount();
        if (!changes) return false;
        closeMenu();
        closePicker();
        leave = proceed;
        state.returnTo = document.activeElement.id || 'nav-trigger';
        $('unsaved-text').textContent = `You have ${changes} unsaved ${changes === 1 ? 'change' : 'changes'}. Save before leaving?`;
        $('unsaved').classList.remove('hidden');
        $('page').inert = true;
        $('leave-save').focus();
        return true;
    };

    let toastTimer = null;
    function toast(message, isError) {
        $('toast').textContent = message;
        $('toast').className = `toast px-notch visible${isError ? ' error' : ''}`;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => $('toast').classList.remove('visible'), 2800);
    }

    // ---------------- Mouse and keyboard ----------------
    const ACTIONS = {
        tab: ({ tab }) => openTab(tab),
        foe: ({ foe }) => { state.foe = foe; showFoe(); },
        slot: ({ slot }) => (state.team[slot] ? openCommands(Number(slot)) : openPicker({ slot: Number(slot) })),
        menu: ({ index }) => {
            const { run } = menu.items[index];
            closeMenu();  // First, so that the keyboard is back where it was.
            run?.();
        },
        'pick-xp-share': () => { if (!state.wholeTeamXp) openPicker({ xpShare: true }); },
        'xp-share-mode': () => setWholeTeamXp(!state.wholeTeamXp),
        animated: () => setSpriteMode(state.spriteMode === 'animated' ? 'static' : 'animated'),
        choose: ({ id }) => choose(id),
        'sort-previous': () => stepSort(-1),
        'sort-next': () => stepSort(1),
        'clear-filters': () => { clearFilters(); $('picker-search').focus(); },
        'close-picker': closePicker,
        save,
        discard,
        stay: closeUnsaved,
        'leave-discard': () => { const go = leave; closeUnsaved(); discard(); go(); },
        'leave-save': async () => {
            const go = leave;
            closeUnsaved();
            // Ask again if something was edited while the save was running.
            if (await save() && !window.navBeforeLeave(go)) go();
        },
    };

    function stepSort(offset) {
        const orders = [...$('picker-sort').options].map((option) => option.value);
        state.sort = orders[(orders.indexOf(state.sort) + offset + orders.length) % orders.length];
        renderRoster();
    }

    // Move to the closest control in the direction of the arrow, like a D-pad.
    function step(key) {
        const [dx, dy] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[key];
        const scope = leave ? $('unsaved') : state.picker ? $('picker') : $('page');
        // After the mouse, go on from the part that it left the cursor on.
        const from = scope.contains(document.activeElement)
            ? document.activeElement
            : scope.querySelector('button.current, .current :is(button, select)');
        const controls = [...scope.querySelectorAll('button:not(:disabled), select, input')].filter((control) =>
            (control.tabIndex >= 0 || (from?.matches('.foe') && control.matches('.foe'))) && control.checkVisibility({ checkVisibilityCSS: true })
            // From below, go to the tab that is open.
            && (from?.matches('.px-tab') || control.getAttribute('aria-current') !== 'false'));
        if (!from) return scope === $('page') ? $(state.tab === 'party' ? 'slot-0' : `foe-${currentFoe()}`) : controls[0];
        const start = from.getBoundingClientRect();
        let best = null;
        for (const control of controls) {
            if (control === from) continue;
            const box = control.getBoundingClientRect();
            const ahead = dx ? (dx > 0 ? box.left - start.right : start.left - box.right) : (dy > 0 ? box.top - start.bottom : start.top - box.bottom);
            if (ahead < -4) continue;
            // Distance to the side only counts where the two do not overlap.
            const aside = dx
                ? Math.max(0, box.top - start.bottom, start.top - box.bottom)
                : Math.max(0, box.left - start.right, start.left - box.right);
            const center = dx ? Math.abs(box.top + box.bottom - start.top - start.bottom) : Math.abs(box.left + box.right - start.left - start.right);
            const cost = ahead + aside * 4 + center / 20;
            if (!best || cost < best.cost) best = { control, cost };
        }
        // Above the arenas is the tab they belong to.
        if (dy < 0 && from.matches('.foe') && !best?.control.matches('.foe')) return document.querySelector('.px-tab[aria-current="true"]');
        return best?.control;
    }

    function onKeyDown(event) {
        if (event.defaultPrevented || event.isComposing) return;
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
            event.preventDefault();
            closeMenu();
            if (!leave && !state.picker) save();
            return;
        }
        if (menu) {
            onMenuKey(event);
            return;
        }
        const menuOpen = !$('nav-menu').classList.contains('hidden');
        if (event.key === 'Escape') {
            if (leave) closeUnsaved();
            else closePicker();
            return;
        }
        if (event.metaKey || event.ctrlKey || event.altKey || menuOpen) return;
        if (event.key === '/' && state.picker && event.target !== $('picker-search')) {
            event.preventDefault();
            $('picker-search').focus();
            return;
        }
        if (event.key === 'Enter' && document.activeElement === document.body) {
            // The mouse left the cursor on this part, but the keyboard is nowhere.
            event.preventDefault();
            document.querySelector('.current[data-act]')?.click();
            return;
        }
        if ((event.key === 'Enter' || event.key === ' ') && event.target.matches('select')) {
            event.preventDefault();
            openList(event.target);
            return;
        }
        if (!event.key.startsWith('Arrow')) return;
        // Left and right move inside the text.
        if (event.target.matches('input') && ['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
        event.preventDefault();  // An arrow would change a dropdown.
        const next = step(event.key);
        if (!next) return;
        if (next.matches('.foe') || (next.matches('.px-tab') && event.target.matches('.px-tab'))) next.click();
        next.focus({ preventScroll: true });
        next.scrollIntoView({ block: 'nearest' });
    }

    // The second half of a double click would land on whatever opened under it.
    const isRepeat = (event) => event.detail > 1 && !event.target.closest('.px-stepper, input, select');

    let closedBy = null;  // The opener of a menu that this click has just closed

    function init() {
        document.addEventListener('mousedown', (event) => {
            // A dropdown opens from anywhere on its part, label included.
            const select = event.target.closest('.fact, .dropdown')?.querySelector('select');
            if (isRepeat(event) || select) event.preventDefault();
            if (isRepeat(event) || $('menu').contains(event.target)) return;
            closedBy = menu && ($(menu.opener).contains(event.target) || menu.opener === select?.id) ? menu.opener : null;
            closeMenu();
            if (select && !closedBy) openList(select);
        });
        // The menu and the tip do not move with the page.
        const leavePlace = () => { closeMenu(); tipFor(null); };
        document.addEventListener('wheel', (event) => { if (!$('menu').contains(event.target)) leavePlace(); }, { passive: true });
        window.addEventListener('resize', leavePlace);
        document.documentElement.addEventListener('pointerleave', () => tipFor(null));
        document.addEventListener('click', (event) => {
            if (isRepeat(event)) return;
            if (event.target === $('picker')) return closePicker();
            const target = event.target.closest('[data-act]');
            const closed = closedBy;
            closedBy = null;
            if (target && target.id !== closed) ACTIONS[target.dataset.act](target.dataset);
            if (tipped && !$('tip').classList.contains('hidden')) openTip();  // The click may have changed it.
        });
        document.addEventListener('keydown', onKeyDown);

        const point = (event) => {
            const pick = event.target.closest('[data-pick]');
            if (pick) say($('picker-help'), pick.dataset.pick);
            const part = event.target.closest('[data-part]')?.dataset.part;
            if (part && part !== state.cursor) setCursor(part);
            tipFor(menu ? null : event.target.closest('[data-tip]'));
            // In the menu the keyboard follows the mouse, as Enter works the current choice.
            event.target.closest('#menu button')?.focus();
        };
        document.addEventListener('focusin', (event) => {
            // Save Team, the menu and the pop-ups have their own highlight.
            if (!event.target.closest('[data-part]')) setCursor(null);
            point(event);
        });
        document.addEventListener('pointermove', (event) => {
            if (event.pointerType !== 'mouse' || event.buttons) return;
            const before = state.cursor;
            point(event);
            // There is one cursor, so the keyboard lets go when the mouse takes it.
            const focused = document.activeElement;
            if (state.cursor !== before && !state.picker && !menu && !focused.closest('.current')) focused.blur();
        });

        $('rotation').addEventListener('change', (event) => setRotation(Number(event.target.value)));
        $('picker-search').addEventListener('input', renderRoster);
        $('picker-type').addEventListener('change', (event) => { state.type = event.target.value; renderRoster(); });

        if (typeof qt === 'undefined' || !qt.webChannelTransport) return;
        new QWebChannel(qt.webChannelTransport, (channel) => {
            bridge = channel.objects?.team;
            // One channel per page, so the menu uses this one.
            window.wireNavSwitcher?.(channel.objects?.nav);
            bridge?.getTeam?.().then(window.initializeTeam);
        });
    }

    // The shell also calls this each time the page is shown again.
    window.initializeTeam = (data) => {
        closeUnsaved();
        closePicker();
        load(data);
    };

    const sameIds = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    const storedIds = (data) => (data?.team_ids ?? (data?.team || []).map((m) => m.id)).map(String);

    function load(data) {
        closeMenu();
        const members = data?.team || [];
        state.team = Array.from({ length: data?.max_size || 6 }, (_, slot) => members[slot] || null);
        // A holder that cannot be looked up right now must not get lost in the next save.
        state.xpShare = data?.xp_share_info || (data?.xp_share ? { id: data.xp_share, n: 'Unknown Pokémon' } : null);
        state.saved = { team: state.team, xpShare: state.xpShare, ids: storedIds(data) };
        state.outdated = false;
        state.loadFailed = Boolean(data?.team_load_failed);
        state.messages = { stale: data?.stale_message || '', loadFailed: data?.load_failed_message || '' };
        state.activeId = data?.companion ?? null;
        state.foe = null;
        state.wholeTeamXp = data?.xp_share_mode === 'oras';
        state.rotation = data?.team_cycle_count || 3;
        state.rotationKey = data?.team_cycle_key ?? '9';
        state.spriteMode = data?.sprite_mode || 'static';
        state.roster = null;  // Pokémon may have been caught or released since.
        render();
    }

    // The team was edited in the Pokémon PC, or a Pokémon was released or traded.
    // Without edits here the page follows. Edits stay, but they cannot be saved over
    // a different team.
    window.teamChangedElsewhere = (data) => {
        pushed = storedIds(data);
        unread = Boolean(data.team_load_failed);
        const slot = state.picker?.slot;
        const chosenFor = state.team[slot];
        if (!data.team_load_failed && (state.loadFailed || !changeCount())) {
            load(data);
        } else {
            // An update that could not be read must not replace the team on screen.
            state.outdated = !sameIds(pushed, state.saved.ids);
            state.roster = null;
            render();
            if (state.outdated) toast(unread ? state.messages.loadFailed : state.messages.stale, true);
        }
        // The picker was opened for a Pokémon that is not in that slot any more.
        if (slot != null && !sameId(chosenFor, state.team[slot])) closePicker();
        if (state.picker) {
            renderRoster();
            loadRoster(state.picker);
        }
    };

    // For probe_real_team_sync.
    window.getTeamState = () => ({
        team: state.team.filter(Boolean).map((m) => String(m.id)),
        ids: state.saved.ids,
        xpShare: state.xpShare && String(state.xpShare.id),
        changes: changeCount(),
        outdated: state.outdated,
        loadFailed: state.loadFailed,
        saving: Boolean(saving),
        roster: state.picker && state.roster ? state.roster.map((m) => String(m.id)) : null,
    });

    // Animations were painted, so load them where the static sprite stood in. Only the
    // pictures change: a new list would lose the player's place in the picker.
    window.refreshTeamSprites = () => {
        if (state.spriteMode !== 'animated') return;
        for (const img of document.querySelectorAll('.sprite:not(.wild *)')) {
            const still = img.getAttribute('src');
            if (still === FALLBACK || !still.endsWith('.png')) continue;
            img.dataset.still = still;
            img.src = spriteUrl({ sprite: still });
        }
    };

    document.addEventListener('DOMContentLoaded', init);
})();
