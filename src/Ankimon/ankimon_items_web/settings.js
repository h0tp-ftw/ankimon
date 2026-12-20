// Settings screen — renders the group schema, tracks dirty state, persists
// via the QWebChannel `settings` bridge object.

(function () {
    'use strict';

    const state = {
        data: null,           // raw payload from Python
        edits: {},            // key → new value (only present if dirty)
        explicitHudOverrides: new Set(),
        explicitGifOverrides: new Set(),
        search: '',
        activeGroup: null,    // currently scrolled-into-view group label
    };

    let bridge = null;
    let nav = null;
    let unsavedGuardOpen = false;
    let pendingInitializeData = null;
    let domReady = false;

    const HUD_TOGGLE_AUTO_SYNC_KEYS = [
        'gui.hud_player_sprite',
        'gui.hud_enemy_sprite',
        'gui.hud_xp_bar',
        'gui.hud_hp_bars',
        'gui.hud_status_badge',
        'gui.hud_owned_indicator',
        'gui.hud_enemy_shiny_indicator',
        'gui.hud_player_shiny_indicator',
    ];
    const GIF_TOGGLE_AUTO_SYNC_KEYS = [
        'gui.reviewer_image_gif',
    ];
    // Event-exclusive tiers (Starter): never persisted as a toggle. Clicking
    // only flashes the chip's border light blue, so the control still responds
    // without pretending the tier can be enabled.
    const EVENT_ONLY_CHIP_KEYS = [
        'battle.auto_catch_starter',
    ];

    function initChannel(cb) {
        if (typeof qt === 'undefined' || !qt.webChannelTransport) {
            console.warn('qt.webChannelTransport unavailable — standalone mode');
            cb(null);
            return;
        }
        try {
            new QWebChannel(qt.webChannelTransport, function (channel) {
                bridge = channel.objects && channel.objects.settings;
                nav = channel.objects && channel.objects.nav;
                window.bridge = bridge;
                window.nav = nav;
                cb(bridge);
            });
        } catch (e) {
            console.warn('QWebChannel init failed — standalone mode', e);
            cb(null);
        }
    }

    window.initializeSettings = function (data) {
        if (!domReady || !document.getElementById('settings-content')) {
            pendingInitializeData = data;
            return;
        }
        try {
            state.data = (data && typeof data === 'object') ? data : {groups: []};
            state.edits = {};  // fresh data resets dirty state
            state.explicitHudOverrides.clear();
            state.explicitGifOverrides.clear();
            renderAll();
        } catch (e) {
            console.error('Ankimon Settings: initializeSettings failed', e);
        }
    };

    function applyPendingInitialize() {
        if (pendingInitializeData !== null) {
            const data = pendingInitializeData;
            pendingInitializeData = null;
            window.initializeSettings(data);
        }
    }

    // ---------- Rendering ----------
    function renderAll() {
        try { renderGroupJumps(); } catch (e) { console.error('renderGroupJumps failed', e); }
        try { renderContent(); } catch (e) { console.error('renderContent failed', e); }
        try { updateHudStylingDependentUi(); } catch (e) { console.error('updateHudStylingDependentUi failed', e); }
        try { applySearchFilter(); } catch (e) { console.error('applySearchFilter failed', e); }
        try { updateDirtyUI(); } catch (e) { console.error('updateDirtyUI failed', e); }
        // Re-run the spy after render so the active button reflects the
        // post-render scroll position (in case the DOM rebuild moved things
        // around).
        try { updateActiveSection(); } catch (e) { console.error('updateActiveSection failed', e); }
    }

    function groups() {
        return (state.data && Array.isArray(state.data.groups)) ? state.data.groups : [];
    }

    function renderGroupJumps() {
        const container = document.getElementById('group-jumps');
        if (!container) return;
        // Build into a fragment then swap atomically to avoid a brief
        // empty-state on every save refresh.
        const frag = document.createDocumentFragment();
        groups().forEach((g) => {
            const btn = document.createElement('button');
            btn.className = 'group-jump';
            btn.dataset.group = g.label;
            const label = document.createElement('span');
            label.textContent = g.label;
            const count = document.createElement('span');
            count.className = 'group-jump-count';
            count.textContent = countSettings(g);
            btn.appendChild(label);
            btn.appendChild(count);
            btn.addEventListener('click', () => scrollToGroup(g.label));
            frag.appendChild(btn);
        });
        container.replaceChildren(frag);
    }

    function countSettings(group) {
        let n = (group.settings || []).length;
        (group.subgroups || []).forEach((s) => { n += (s.settings || []).length; });
        return n;
    }

    function renderContent() {
        const root = document.getElementById('settings-content');
        if (!root) return;
        // Build the whole settings tree into a fragment off-DOM, then swap
        // it in atomically. Without this, every save → re-fetch cycle
        // flashes an empty form area while ~60 rows rebuild sequentially.
        const frag = document.createDocumentFragment();
        groups().forEach((group) => {
            const groupEl = document.createElement('section');
            groupEl.className = 'settings-group';
            groupEl.dataset.group = group.label;

            const header = document.createElement('div');
            header.className = 'settings-group-header';
            const title = document.createElement('h2');
            title.className = 'settings-group-title';
            title.textContent = group.label;
            const count = document.createElement('span');
            count.className = 'settings-group-count';
            count.textContent = countSettings(group) + ' settings';
            header.appendChild(title);
            header.appendChild(count);
            groupEl.appendChild(header);

            (group.settings || []).forEach((s) => {
                groupEl.appendChild(buildSettingRow(s));
            });

            (group.subgroups || []).forEach((sub) => {
                const subEl = document.createElement('div');
                subEl.className = 'settings-subgroup';
                subEl.dataset.subgroup = sub.label;
                const subTitle = document.createElement('div');
                subTitle.className = 'settings-subgroup-title';
                subTitle.textContent = sub.label;
                subEl.appendChild(subTitle);
                (sub.settings || []).forEach((s) => {
                    subEl.appendChild(buildSettingRow(s));
                });
                groupEl.appendChild(subEl);
            });

            frag.appendChild(groupEl);
        });
        root.replaceChildren(frag);
    }

    function buildSettingRow(setting) {
        const row = document.createElement('div');
        row.className = 'setting-row';
        row.dataset.key = setting.key;
        row.dataset.label = (setting.label || '').toLowerCase();
        row.dataset.desc = [setting.description, ...(setting.options || []).map(o => o.label)]
            .join(' ').toLowerCase();

        // Info column
        const info = document.createElement('div');
        info.className = 'setting-info';
        const label = document.createElement('span');
        label.className = 'setting-label';
        label.textContent = setting.label;
        info.appendChild(label);
        // Config key only surfaces in dev mode — irrelevant noise otherwise.
        if (state.data && state.data.dev_mode) {
            const key = document.createElement('span');
            key.className = 'setting-key';
            key.textContent = setting.key;
            info.appendChild(key);
        }
        if (setting.description) {
            const desc = document.createElement('div');
            desc.className = 'setting-description';
            desc.innerHTML = setting.description;
            info.appendChild(desc);
        }
        row.appendChild(info);

        // Control column
        const control = document.createElement('div');
        control.className = 'setting-control';
        control.appendChild(buildControl(setting));
        row.appendChild(control);

        if (setting.note && setting.note.html) {
            row.appendChild(buildSettingNote(setting.note));
        }

        return row;
    }

    function buildControl(setting) {
        switch (setting.type) {
            case 'boolean':
                return buildToggle(setting);
            case 'select':
                return buildSelect(setting);
            case 'int':
            case 'float':
                return buildNumberInput(setting);
            case 'chips':
                return buildChipGroup(setting);
            case 'wishlist':
                return buildWishlistControl(setting);
            case 'password':
                return buildPasswordInput(setting);
            default:
                return buildTextInput(setting);
        }
    }

    /**
     * Builds a password input field for sensitive credential settings.
     *
     * Creates a masked input field with placeholder text and change tracking.
     *
     * @param {Object} setting - The setting configuration object.
     * @returns {HTMLElement} The password input element.
     */
    function buildPasswordInput(setting) {
        const input = document.createElement('input');
        const savedPlaceholder = setting.secret_placeholder || '';
        input.type = 'password';
        input.className = 'setting-input';
        input.value = currentValue(setting) ?? '';
        input.placeholder = setting.secret_configured
            ? 'API key saved — type to replace it'
            : 'Enter your API key';
        input.autocomplete = 'new-password';
        input.spellcheck = false;
        input.addEventListener('focus', () => {
            if (setting.secret_configured && input.value === savedPlaceholder) {
                input.select();
            }
        });
        input.addEventListener('input', () => {
            setEdit(setting.key, input.value);
            updateDirtyUI();
            markRowDirty(setting.key);
        });
        return input;
    }

    function buildWishlistControl(setting) {
        const isItemWishlist = setting.key === 'gui.item_wishlist';
        const itemOptions = (setting.item_options || []).map((item) => ({
            id: String(item.id),
            name: item.name || String(item.id).replace(/-/g, ' '),
        }));
        const itemNames = new Map(itemOptions.map((item) => [item.id, item.name]));
        // "Choose from Bag…" mirrors the Always-Catch "Choose from Caught…":
        // the grid lists only items the player owns; search covers the full pool.
        const bagItems = (setting.bag_items || [])
            .map(String)
            .filter((id) => itemNames.has(id))
            .map((id) => ({ id, name: itemNames.get(id) }));

        if (!isItemWishlist && setting.names) {
            state._wishlistNames = state._wishlistNames || {};
            for (const [id, name] of Object.entries(setting.names)) {
                state._wishlistNames[Number(id)] = name;
            }
        }

        const wrap = document.createElement('div');
        wrap.className = 'setting-wishlist';

        // Search row: text input + buttons + dropdown
        const searchRow = document.createElement('div');
        searchRow.className = 'wishlist-search-row';

        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'setting-input';
        input.placeholder = isItemWishlist ? 'Search item name…' : 'Search Pokémon name…';

        const addBtn = document.createElement('button');
        addBtn.type = 'button';
        addBtn.className = 'wishlist-add-btn';
        addBtn.textContent = 'Add';
        addBtn.title = 'Add top search result';

        const chooseBtn = document.createElement('button');
        chooseBtn.type = 'button';
        chooseBtn.className = 'wishlist-choose-btn';
        chooseBtn.textContent = isItemWishlist ? 'Choose from Bag…' : 'Choose from Caught…';
        chooseBtn.title = isItemWishlist
            ? 'Open dialog to select from items in your bag'
            : 'Open dialog to select from caught Pokémon';

        const dropdown = document.createElement('div');
        dropdown.className = 'wishlist-dropdown hidden';

        searchRow.append(input, addBtn, dropdown);

        // Action row for Choose from Caught button
        const actionRow = document.createElement('div');
        actionRow.className = 'wishlist-action-row';
        actionRow.append(chooseBtn);

        // Chip list showing currently added Pokémon
        const chipList = document.createElement('div');
        chipList.className = 'wishlist-chips';

        let activeModalBackdrop = null;
        let activeModalGrid = null;
        let activeCardById = new Map();
        let caughtPokemon = [];

        function getValues() {
            const values = currentValue(setting);
            if (!Array.isArray(values)) return [];
            return isItemWishlist ? values.map(String) : values.map(Number);
        }

        function toggleEntry(id, name) {
            const current = getValues();
            let next;
            if (current.includes(id)) {
                next = current.filter((v) => v !== id);
            } else {
                if (!isItemWishlist) {
                    (state._wishlistNames = state._wishlistNames || {})[id] = name;
                }
                next = [...current, id];
            }
            setEdit(setting.key, next);
            renderChips();
            updateDirtyUI();
            markRowDirty(setting.key);

            if (activeModalGrid) {
                updateModalCard(id);
            }
        }

        function addEntry(id, name) {
            const current = getValues();
            if (!current.includes(id)) {
                if (!isItemWishlist) {
                    (state._wishlistNames = state._wishlistNames || {})[id] = name;
                }
                const next = [...current, id];
                setEdit(setting.key, next);
                renderChips();
                updateDirtyUI();
                markRowDirty(setting.key);

                if (activeModalGrid) {
                    updateModalCard(id);
                }
            }
            input.value = '';
            dropdown.innerHTML = '';
            dropdown.classList.add('hidden');
        }

        function renderChips() {
            chipList.innerHTML = '';
            const values = getValues();
            if (values.length === 0) {
                const empty = document.createElement('span');
                empty.className = 'wishlist-empty';
                empty.textContent = isItemWishlist ? 'No items added yet.' : 'No Pokémon added yet.';
                chipList.appendChild(empty);
                return;
            }
            values.forEach((id) => {
                const chip = document.createElement('span');
                chip.className = 'wishlist-chip';
                const cached = isItemWishlist ? {} : (state._wishlistNames = state._wishlistNames || {});
                const name = isItemWishlist ? itemNames.get(id) : cached[id];
                chip.textContent = name
                    ? (isItemWishlist ? name : `${name} (#${id})`)
                    : (isItemWishlist ? id : `#${id}`);
                const x = document.createElement('button');
                x.type = 'button';
                x.textContent = '×';
                x.className = 'wishlist-chip-remove';
                x.title = 'Remove';
                x.addEventListener('click', () => {
                    const next = getValues().filter((v) => v !== id);
                    setEdit(setting.key, next);
                    renderChips();
                    updateDirtyUI();
                    markRowDirty(setting.key);

                    if (activeModalGrid) {
                        updateModalCard(id);
                    }
                });
                chip.appendChild(x);
                chipList.appendChild(chip);
            });
        }
        renderChips();

        let lastResults = [];
        let searchTimer = null;

        const performSearch = () => {
            const q = input.value.trim();
            if (q.length < 2) {
                dropdown.classList.add('hidden');
                dropdown.innerHTML = '';
                lastResults = [];
                return;
            }
            if (isItemWishlist) {
                lastResults = itemOptions.filter((item) =>
                    item.name.toLowerCase().includes(q.toLowerCase())
                    || item.id.toLowerCase().includes(q.toLowerCase())
                ).slice(0, 20);
                dropdown.innerHTML = '';
                if (lastResults.length === 0) {
                    dropdown.classList.add('hidden');
                    return;
                }
                dropdown.classList.remove('hidden');
                lastResults.forEach((item) => {
                    const opt = document.createElement('div');
                    opt.className = 'wishlist-option';
                    opt.textContent = item.name;
                    opt.addEventListener('click', () => addEntry(item.id, item.name));
                    dropdown.appendChild(opt);
                });
                return;
            }
            if (!bridge || !bridge.searchPokemon) return;
            bridge.searchPokemon(q, (res) => {
                dropdown.innerHTML = '';
                lastResults = (res && res.results) || [];
                if (lastResults.length === 0) {
                    dropdown.classList.add('hidden');
                    return;
                }
                dropdown.classList.remove('hidden');
                lastResults.forEach((r) => {
                    const opt = document.createElement('div');
                    opt.className = 'wishlist-option';
                    opt.textContent = `${r.name} (#${r.id})`;
                    opt.addEventListener('click', () => addEntry(r.id, r.name));
                    dropdown.appendChild(opt);
                });
            });
        };

        const handleAddTopResult = () => {
            const q = input.value.trim();
            if (q.length < 2) return;

            if (isItemWishlist) {
                const result = itemOptions.find((item) =>
                    item.name.toLowerCase().includes(q.toLowerCase())
                    || item.id.toLowerCase().includes(q.toLowerCase())
                );
                if (result) addEntry(result.id, result.name);
                return;
            }

            if (lastResults.length > 0 && lastResults[0].name.toLowerCase().includes(q.toLowerCase())) {
                addEntry(lastResults[0].id, lastResults[0].name);
                return;
            }

            if (!bridge || !bridge.searchPokemon) return;
            clearTimeout(searchTimer);
            bridge.searchPokemon(q, (res) => {
                const results = (res && res.results) || [];
                if (results.length > 0) {
                    addEntry(results[0].id, results[0].name);
                }
            });
        };

        input.addEventListener('input', () => {
            clearTimeout(searchTimer);
            searchTimer = setTimeout(performSearch, 250);
        });

        input.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                handleAddTopResult();
            }
        });

        addBtn.addEventListener('click', () => {
            handleAddTopResult();
        });

        // Modal Suggestions logic
        function renderModalGrid(grid) {
            grid.innerHTML = '';
            activeCardById = new Map();
            const entries = isItemWishlist
                ? bagItems
                : caughtPokemon.map((pokemon) => ({
                    id: Number(pokemon.id),
                    name: pokemon.name,
                }));
            if (entries.length === 0) {
                const empty = document.createElement('div');
                empty.className = 'wishlist-suggestions-empty';
                empty.textContent = isItemWishlist
                    ? 'No wishlist-eligible items in your bag. Use the search box to add any item.'
                    : 'No caught Pokémon found.';
                grid.appendChild(empty);
                return;
            }
            const activeValues = getValues();
            entries.forEach((entry) => {
                const isInWishlist = activeValues.includes(entry.id);

                const card = document.createElement('button');
                card.type = 'button';
                card.className = `wishlist-suggestion-card${isInWishlist ? ' in-wishlist' : ''}`;
                card.title = isItemWishlist ? entry.name : `${entry.name} (#${entry.id})`;
                card.setAttribute('aria-pressed', String(isInWishlist));

                const img = document.createElement('img');
                img.className = 'wishlist-suggestion-sprite';
                img.alt = '';
                img.src = isItemWishlist
                    ? `../user_files/sprites/items/${encodeURIComponent(entry.id)}.png`
                    : `../user_files/sprites/front_default/${entry.id}.png`;
                let triedBundledItemSprite = false;
                img.onerror = () => {
                    if (isItemWishlist) {
                        if (!triedBundledItemSprite) {
                            triedBundledItemSprite = true;
                            img.src = `../addon_sprites/items/${encodeURIComponent(entry.id)}.png`;
                        } else {
                            img.hidden = true;
                        }
                    } else {
                        img.src = '../user_files/sprites/front_default/0.png';
                    }
                };

                const nameLbl = document.createElement('div');
                nameLbl.className = 'wishlist-suggestion-name';
                nameLbl.textContent = entry.name;

                card.append(img, nameLbl);
                card.addEventListener('click', () => toggleEntry(entry.id, entry.name));
                grid.appendChild(card);
                activeCardById.set(entry.id, card);
            });
        }

        function updateModalCard(id) {
            const card = activeCardById.get(id);
            if (!card) return;
            const isInWishlist = getValues().includes(id);
            card.classList.toggle('in-wishlist', isInWishlist);
            card.setAttribute('aria-pressed', String(isInWishlist));
        }

        function openChooseModal() {
            if (activeModalBackdrop) return;

            const backdrop = document.createElement('div');
            backdrop.className = 'wishlist-modal-backdrop';
            activeModalBackdrop = backdrop;

            const content = document.createElement('div');
            content.className = 'wishlist-modal-content';

            const header = document.createElement('div');
            header.className = 'wishlist-modal-header';

            const title = document.createElement('h3');
            title.className = 'wishlist-modal-title';
            title.textContent = isItemWishlist ? 'Select from Bag' : 'Select from Caught Pokémon';

            const closeBtn = document.createElement('button');
            closeBtn.type = 'button';
            closeBtn.className = 'wishlist-modal-close';
            closeBtn.textContent = '×';
            closeBtn.title = 'Close';

            const close = () => {
                backdrop.remove();
                activeModalBackdrop = null;
                activeModalGrid = null;
                activeCardById = new Map();
                document.removeEventListener('keydown', handleEsc);
            };

            const handleEsc = (e) => {
                if (e.key === 'Escape') {
                    close();
                }
            };

            closeBtn.addEventListener('click', close);
            backdrop.addEventListener('click', (e) => {
                if (e.target === backdrop) close();
            });
            document.addEventListener('keydown', handleEsc);

            header.append(title, closeBtn);

            const body = document.createElement('div');
            body.className = 'wishlist-modal-body';

            const subtitle = document.createElement('div');
            subtitle.className = 'wishlist-modal-subtitle';
            subtitle.textContent = isItemWishlist
                ? 'Toggle items below to add them to your Item Wishlist:'
                : 'Toggle Pokémon below to add them to your Always-Catch Wishlist:';

            const grid = document.createElement('div');
            grid.className = 'wishlist-suggestions-grid';
            activeModalGrid = grid;

            body.append(subtitle, grid);
            content.append(header, body);
            backdrop.append(content);
            document.body.appendChild(backdrop);

            if (isItemWishlist) {
                renderModalGrid(grid);
            } else if (bridge && bridge.getCaughtPokemon) {
                bridge.getCaughtPokemon((res) => {
                    caughtPokemon = (res && res.results) || [];
                    renderModalGrid(grid);
                });
            } else {
                renderModalGrid(grid);
            }
        }

        chooseBtn.addEventListener('click', openChooseModal);

        // Close dropdown on outside click
        document.addEventListener('click', (e) => {
            if (!searchRow.contains(e.target)) {
                dropdown.classList.add('hidden');
            }
        });

        wrap.append(searchRow, actionRow, chipList);
        return wrap;
    }

    function buildChipGroup(setting) {
        const wrap = document.createElement('div');
        wrap.className = 'setting-chips';
        (setting.chips || []).forEach((chip) => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'setting-chip';
            btn.dataset.key = chip.key;
            const eventOnly = EVENT_ONLY_CHIP_KEYS.includes(chip.key);
            if (eventOnly) btn.classList.add('event-exclusive');
            const current = (Object.prototype.hasOwnProperty.call(state.edits, chip.key))
                ? state.edits[chip.key] : chip.value;
            if (current && !eventOnly) btn.classList.add('active');
            btn.textContent = chip.label;
            if (eventOnly) {
                btn.addEventListener('click', () => {
                    // Restart the flash when clicked repeatedly mid-animation.
                    btn.classList.remove('flash');
                    void btn.offsetWidth;
                    btn.classList.add('flash');
                });
                btn.addEventListener('animationend', () => btn.classList.remove('flash'));
                wrap.appendChild(btn);
                return;
            }
            btn.addEventListener('click', () => {
                if (
                    ['gui.hud_xp_bar', 'gui.hud_hp_bars'].includes(chip.key)
                    && !getSettingValue('gui.hud_styling')
                ) {
                    showToast('Please enable Styling for bars to show', false, true);
                    return;
                }
                const now = !btn.classList.contains('active');
                // Manually track edits since chips don't go through setEdit's
                // findSetting() lookup (each chip's "setting" is a sub-entry).
                if (chip.value === now) {
                    delete state.edits[chip.key];
                } else {
                    state.edits[chip.key] = now;
                }
                btn.classList.toggle('active', now);
                if (chip.key === 'gui.hud_styling') {
                    updateHudStylingDependentUi();
                }
                updateDirtyUI();
                markChipRowDirty(setting.key);
            });
            wrap.appendChild(btn);
        });
        return wrap;
    }

    function buildSettingNote(note) {
        const row = document.createElement('div');
        row.className = 'settings-note';
        const icon = document.createElement('span');
        icon.className = 'settings-note-icon';
        if (note.icon_label) icon.setAttribute('aria-label', note.icon_label);
        icon.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            + '<circle cx="12" cy="12" r="9.25"></circle>'
            + '<circle cx="12" cy="7.5" r="1.25" fill="currentColor" stroke="none"></circle>'
            + '<path d="M12 11v6" stroke-linecap="round"></path>'
            + '</svg>';
        const text = document.createElement('p');
        text.className = 'settings-note-text';
        text.innerHTML = note.html;
        // Outbound links open in the user's default browser, never in the
        // embedded web view (which would navigate away from Settings).
        text.querySelectorAll('a.settings-note-link').forEach((link) => {
            link.addEventListener('click', (event) => {
                event.preventDefault();
                const url = link.dataset.url;
                if (bridge && bridge.openExternalLink && url) {
                    bridge.openExternalLink(url);
                }
            });
        });
        row.append(icon, text);
        return row;
    }

    function markChipRowDirty(rowKey) {
        const row = document.querySelector(`.setting-row[data-key="${cssEscape(rowKey)}"]`);
        if (!row) return;
        const anyDirty = Array.from(row.querySelectorAll('.setting-chip')).some((c) =>
            Object.prototype.hasOwnProperty.call(state.edits, c.dataset.key));
        row.classList.toggle('dirty', anyDirty);
    }

    function buildToggle(setting) {
        const wrap = document.createElement('div');
        wrap.className = 'setting-toggle';
        const current = currentValue(setting);
        ['Enabled', 'Disabled'].forEach((label, i) => {
            const isOn = (i === 0 && current) || (i === 1 && !current);
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'setting-toggle-option' + (isOn ? ' active' : '') + (i === 1 ? ' off' : '');
            btn.textContent = label;
            btn.addEventListener('click', () => {
                const nextValue = i === 0;
                if (setting.key === 'gui.show_sprites_across_ankimon') {
                    // A new master-toggle action starts a new sync transaction.
                    // HUD choices only count as overrides when the user reselects
                    // them after this automatic synchronization.
                    state.explicitHudOverrides.clear();
                    setEdit(setting.key, nextValue);
                    syncHudTogglesForSpriteVisibility();
                    HUD_TOGGLE_AUTO_SYNC_KEYS.forEach(refreshBooleanControl);
                } else if (setting.key === 'gui.gif_in_collection') {
                    state.explicitGifOverrides.clear();
                    setEdit(setting.key, nextValue);
                    syncGifTogglesForGifVisibility();
                    GIF_TOGGLE_AUTO_SYNC_KEYS.forEach(refreshBooleanControl);
                } else {
                    if (HUD_TOGGLE_AUTO_SYNC_KEYS.includes(setting.key)) {
                        state.explicitHudOverrides.add(setting.key);
                    }
                    if (GIF_TOGGLE_AUTO_SYNC_KEYS.includes(setting.key)) {
                        state.explicitGifOverrides.add(setting.key);
                    }
                    setEdit(setting.key, nextValue);
                }
                updateToggleButtons(wrap, setting.key);
                if (setting.key === 'gui.hud_styling') {
                    updateHudStylingDependentUi();
                }
                updateDirtyUI();
                markRowDirty(setting.key);
            });
            wrap.appendChild(btn);
        });
        return wrap;
    }

    /**
     * Repaints whichever control currently renders `key` after its value was
     * changed programmatically. Every HUD element ships as a `.setting-chip`
     * inside one shared chip row rather than as its own boolean row, so a
     * `.setting-row`-only lookup would silently refresh nothing; the toggle
     * branch keeps working if a key is ever promoted to a row of its own.
     */
    function refreshBooleanControl(key) {
        const value = !!getSettingValue(key);
        const selector = cssEscape(key);
        document.querySelectorAll(`.setting-chip[data-key="${selector}"]`)
            .forEach((chip) => chip.classList.toggle('active', value));
        document.querySelectorAll(`.setting-row[data-key="${selector}"] .setting-toggle`)
            .forEach((toggle) => updateToggleButtons(toggle, key));
    }

    function updateToggleButtons(wrap, key) {
        const value = getSettingValue(key);
        const btns = wrap.querySelectorAll('.setting-toggle-option');
        btns.forEach((btn, idx) => {
            const isOn = (idx === 0 && value) || (idx === 1 && !value);
            btn.classList.toggle('active', isOn);
            btn.classList.toggle('off', idx === 1);
        });
    }

    function syncHudTogglesForSpriteVisibility() {
        const mainKey = 'gui.show_sprites_across_ankimon';
        const mainValue = getSettingValue(mainKey);
        if (mainValue === undefined) return;

        HUD_TOGGLE_AUTO_SYNC_KEYS.forEach((key) => {
            if (getSettingValue(key) !== mainValue) {
                // Programmatic synchronization changes dirty state but must not
                // mark the HUD key as an explicit user override. setEdit also
                // correctly removes the edit if sync restores the saved value.
                setEdit(key, mainValue);
            }
        });
    }

    function syncGifTogglesForGifVisibility() {
        const mainValue = getSettingValue('gui.gif_in_collection');
        if (mainValue === undefined) return;

        GIF_TOGGLE_AUTO_SYNC_KEYS.forEach((key) => {
            if (getSettingValue(key) !== mainValue) {
                setEdit(key, mainValue);
            }
        });
    }

    function buildSelect(setting) {
        const sel = document.createElement('select');
        sel.className = 'setting-select';
        sel.setAttribute('aria-label', setting.label);
        const current = currentValue(setting);
        (setting.options || []).forEach((opt) => {
            const o = document.createElement('option');
            o.value = (opt.value === null || opt.value === undefined) ? '__null__' : String(opt.value);
            o.textContent = opt.label;
            if (opt.value === current) o.selected = true;
            sel.appendChild(o);
        });
        sel.addEventListener('change', () => {
            if (sel.selectedIndex < 0) return;
            // Preserve the schema value (including numeric battle modes and null regions).
            setEdit(setting.key, setting.options[sel.selectedIndex].value);
            if (setting.key === 'battle.automatic_battle') applySearchFilter();
            updateDirtyUI();
            markRowDirty(setting.key);
        });
        return sel;
    }

    function buildNumberInput(setting) {
        const input = document.createElement('input');
        input.type = 'text';  // text so range strings like "1-3" work too
        input.className = 'setting-input numeric';
        input.value = currentValue(setting);
        input.addEventListener('input', () => {
            const raw = input.value.trim();
            // Allow ranges for cards_per_round; otherwise coerce to number.
            if (setting.key === 'battle.cards_per_round' && raw.includes('-')) {
                setEdit(setting.key, raw);
            } else if (raw === '') {
                setEdit(setting.key, raw);
            } else {
                const n = Number(raw);
                setEdit(setting.key, Number.isFinite(n) ? n : raw);
            }
            updateDirtyUI();
            markRowDirty(setting.key);
        });
        return input;
    }

    function buildTextInput(setting) {
        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'setting-input';
        input.value = currentValue(setting) ?? '';
        input.addEventListener('input', () => {
            setEdit(setting.key, input.value);
            updateDirtyUI();
            markRowDirty(setting.key);
        });
        return input;
    }

    function currentValue(setting) {
        if (Object.prototype.hasOwnProperty.call(state.edits, setting.key)) {
            return state.edits[setting.key];
        }
        return setting.value;
    }

    // ---------- Edit tracking ----------
    function setEdit(key, value) {
        const original = findSetting(key);
        if (!original) return;
        if (deepEqual(original.value, value)) {
            delete state.edits[key];
        } else {
            state.edits[key] = value;
        }
    }

    function findSetting(key) {
        for (const g of groups()) {
            for (const s of (g.settings || [])) {
                if (s.key === key) return s;
                if (s.type === 'chips') {
                    for (const chip of (s.chips || [])) {
                        if (chip.key === key) return chip;
                    }
                }
            }
            for (const sub of (g.subgroups || [])) {
                for (const s of (sub.settings || [])) {
                    if (s.key === key) return s;
                    if (s.type === 'chips') {
                        for (const chip of (s.chips || [])) {
                            if (chip.key === key) return chip;
                        }
                    }
                }
            }
        }
        return null;
    }

    function getSettingValue(key) {
        if (Object.prototype.hasOwnProperty.call(state.edits, key)) {
            return state.edits[key];
        }
        const setting = findSetting(key);
        return setting ? setting.value : undefined;
    }

    function updateHudStylingDependentUi() {
        const stylingEnabled = !!getSettingValue('gui.hud_styling');
        const xpBarToggle = document.querySelector(
            '.setting-chip[data-key="gui.hud_xp_bar"]'
        );
        const hpBarsToggle = document.querySelector(
            '.setting-chip[data-key="gui.hud_hp_bars"]'
        );
        [xpBarToggle, hpBarsToggle].forEach((toggle) => {
            if (!toggle) return;
            toggle.classList.toggle('unavailable', !stylingEnabled);
            toggle.setAttribute('aria-disabled', String(!stylingEnabled));
            toggle.title = stylingEnabled
                ? ''
                : 'Enable Styling to use HUD bars';
        });

        const capturedStateToggle = document.querySelector(
            '.setting-chip[data-key="gui.hud_owned_indicator"]'
        );
        if (capturedStateToggle) {
            capturedStateToggle.textContent = stylingEnabled
                ? 'Pokéball Icon'
                : 'Captured State';
            const row = capturedStateToggle.closest('.setting-row');
            if (row) {
                row.dataset.label = Array.from(
                    row.querySelectorAll('.setting-chip')
                ).map((chip) => chip.textContent.toLowerCase()).join(' ');
            }
        }
    }

    function deepEqual(a, b) {
        if (a === b) return true;
        if (typeof a !== typeof b) return false;
        return JSON.stringify(a) === JSON.stringify(b);
    }

    function markRowDirty(key) {
        document.querySelectorAll('.setting-row').forEach((row) => {
            if (row.dataset.key !== key) return;
            row.classList.toggle('dirty',
                Object.prototype.hasOwnProperty.call(state.edits, key));
        });
    }

    function updateDirtyUI() {
        const n = Object.keys(state.edits).length;
        const dirty = n > 0;
        const saveBtn = document.getElementById('save-btn');
        const discardBtn = document.getElementById('discard-btn');
        const pill = document.getElementById('dirty-count');
        const status = document.getElementById('save-status');
        if (saveBtn) {
            saveBtn.disabled = !dirty;
            saveBtn.classList.toggle('dirty', dirty);
        }
        if (discardBtn) {
            discardBtn.classList.toggle('hidden', !dirty);
        }
        if (pill) {
            pill.classList.toggle('hidden', !dirty);
            if (dirty) pill.textContent = n;
        }
        if (status) {
            if (dirty) {
                status.textContent = n + ' unsaved';
                status.style.color = 'var(--accent-gold)';
            } else {
                status.textContent = 'All saved';
                status.style.color = 'var(--accent-green)';
            }
        }
        // Sync the row-level dirty markers (in case render rebuilt them).
        // Chip rows key their edits under each chip's sub-key, not the row's
        // group key, so fall back to scanning the row's chips for those.
        document.querySelectorAll('.setting-row').forEach((row) => {
            let rowDirty = Object.prototype.hasOwnProperty.call(state.edits, row.dataset.key);
            if (!rowDirty) {
                rowDirty = Array.from(row.querySelectorAll('.setting-chip')).some((c) =>
                    Object.prototype.hasOwnProperty.call(state.edits, c.dataset.key));
            }
            row.classList.toggle('dirty', rowDirty);
        });
    }

    // ---------- Search ----------
    function applySearchFilter() {
        const q = state.search;
        const catchUncollected = getSettingValue('battle.automatic_battle') === 3;
        const matches = row => !q || row.dataset.label.includes(q) || row.dataset.desc.includes(q);
        // Searching either setting should leave the mode selector accessible.
        const battleMatch = Array.from(document.querySelectorAll(
            '.setting-row[data-key="battle.automatic_battle"], .setting-row[data-key="battle.auto_catch_scope"]'
        )).some(matches);
        const empty = document.getElementById('settings-empty');
        let visible = 0;
        document.querySelectorAll('.settings-group').forEach((groupEl) => {
            let groupVisible = 0;
            groupEl.querySelectorAll('.setting-row').forEach((row) => {
                let hit = matches(row);
                if (row.dataset.key === 'battle.automatic_battle') hit = battleMatch;
                if (row.dataset.key === 'battle.auto_catch_scope') hit = battleMatch && catchUncollected;
                row.classList.toggle('hidden', !hit);
                if (hit) groupVisible++;
            });
            // Hide empty subgroups
            groupEl.querySelectorAll('.settings-subgroup').forEach((sub) => {
                const anyHit = Array.from(sub.querySelectorAll('.setting-row'))
                    .some((r) => !r.classList.contains('hidden'));
                sub.classList.toggle('hidden', !anyHit);
            });
            groupEl.classList.toggle('hidden', groupVisible === 0);
            visible += groupVisible;
        });
        if (empty) empty.classList.toggle('hidden', visible > 0);
    }

    // ---------- Save ----------
    function onSave(onDone) {
        // onDone (optional) fires only after a successful save/no-op, so
        // callers like the unsaved-changes guard can chain navigation.
        const done = typeof onDone === 'function' ? onDone : null;
        if (!bridge) { if (done) done(); return; }
        const edits = {...state.edits};
        if (Object.keys(edits).length === 0) { if (done) done(); return; }
        const payload = {
            values: edits,
            explicit_hud_overrides: Array.from(state.explicitHudOverrides),
            explicit_gif_overrides: Array.from(state.explicitGifOverrides),
        };
        // Stringify so the bridge sees a stable `str` parameter — see the
        // SettingsBridge.saveSettings comment for why we avoid passing the
        // dict directly through QVariant.
        bridge.saveSettings(JSON.stringify(payload), function (result) {
            if (!result) { if (done) done(); return; }
            if (result.ok) {
                const adj = (result.adjustments || []).join('\n');
                const msg = adj ? result.message + '\n' + adj : result.message;
                showToast(msg);
                // Re-fetch fresh data so the UI reflects what was actually
                // persisted (including any clamping).
                bridge.getSettings(function (fresh) {
                    if (fresh) window.initializeSettings(fresh);
                    if (done) done();
                });
            } else {
                showToast(result.message || 'Save failed', true);
                // Save failed — do not run onDone; keep the user on the page.
            }
        });
    }

    // Unsaved-changes guard for navigation away from Settings. Returns true
    // when it takes ownership of navigation (a modal is shown); the shared
    // nav switcher then waits for the user's choice before leaving.
    function guardUnsavedNavigation(proceed) {
        if (Object.keys(state.edits).length === 0) return false;
        showUnsavedGuardModal(proceed);
        return true;
    }

    function showUnsavedGuardModal(proceed) {
        if (unsavedGuardOpen) return;
        unsavedGuardOpen = true;
        const n = Object.keys(state.edits).length;

        const backdrop = document.createElement('div');
        backdrop.className = 'wishlist-modal-backdrop';

        const content = document.createElement('div');
        content.className = 'wishlist-modal-content';
        content.style.maxWidth = '420px';

        const header = document.createElement('div');
        header.className = 'wishlist-modal-header';
        const title = document.createElement('h3');
        title.className = 'wishlist-modal-title';
        title.textContent = 'Unsaved Changes';
        header.appendChild(title);

        const body = document.createElement('div');
        body.className = 'wishlist-modal-body';
        const msg = document.createElement('div');
        msg.className = 'wishlist-modal-subtitle';
        msg.textContent = 'You have ' + n + ' unsaved ' +
            (n === 1 ? 'change' : 'changes') +
            '. Save before leaving, discard them, or stay on this page?';
        body.appendChild(msg);

        const close = () => {
            backdrop.remove();
            unsavedGuardOpen = false;
            document.removeEventListener('keydown', handleEsc);
        };
        const handleEsc = (e) => { if (e.key === 'Escape') close(); };

        const actions = document.createElement('div');
        actions.style.display = 'flex';
        actions.style.gap = '10px';
        actions.style.justifyContent = 'flex-end';

        const stayBtn = document.createElement('button');
        stayBtn.type = 'button';
        stayBtn.className = 'settings-discard-btn';
        stayBtn.textContent = 'Stay';
        stayBtn.addEventListener('click', close);

        const discardBtn = document.createElement('button');
        discardBtn.type = 'button';
        discardBtn.className = 'settings-discard-btn';
        discardBtn.textContent = 'Discard & Leave';
        discardBtn.addEventListener('click', () => {
            state.edits = {};
            state.explicitHudOverrides.clear();
            renderAll();
            close();
            proceed();
        });

        const saveBtn = document.createElement('button');
        saveBtn.type = 'button';
        saveBtn.className = 'settings-discard-btn';
        saveBtn.style.color = 'var(--accent-green)';
        saveBtn.style.borderColor = 'var(--accent-green)';
        saveBtn.textContent = 'Save & Leave';
        saveBtn.addEventListener('click', () => {
            close();
            onSave(proceed);
        });

        actions.append(stayBtn, discardBtn, saveBtn);
        body.appendChild(actions);
        content.append(header, body);
        backdrop.append(content);
        // Clicking the dim backdrop keeps the user on the page (safe default).
        backdrop.addEventListener('click', (e) => { if (e.target === backdrop) close(); });
        document.addEventListener('keydown', handleEsc);
        document.body.appendChild(backdrop);
    }

    function onDiscard() {
        if (Object.keys(state.edits).length === 0) return;
        state.edits = {};
        state.explicitHudOverrides.clear();
        renderAll();
        showToast('Changes discarded');
    }

    function showToast(message, isError, isHudBarsNotice) {
        if (!message) return;
        const toast = document.getElementById('toast');
        if (!toast) return;
        toast.textContent = message;
        toast.classList.toggle('error', !!isError);
        toast.classList.toggle('hud-bars-notice', !!isHudBarsNotice);
        toast.classList.add('visible');
        clearTimeout(toast._timer);
        toast._timer = setTimeout(() => toast.classList.remove('visible'), 2800);
    }

    // ---------- Scroll spy / jumps ----------
    //
    // Approach (after several iterations):
    // 1. Clicking a section in the sidebar SETS the active state directly
    //    and suppresses the scroll-spy for 1.5s. This means the user's
    //    explicit choice wins even when the scroll lands at max (e.g.
    //    Generations near the bottom of a short page).
    // 2. Otherwise the spy runs on scroll. The active section is the LAST
    //    one whose top has crossed a reading line near the top of the
    //    scroller — the classic "where am I" check.
    // 3. When the user is at max scroll AND later sections couldn't reach
    //    the line, fall back to whichever section's top is closest to
    //    (just below) the line. That's how Study/Generations become
    //    select-able via manual scrolling on short content.

    let suppressSpyUntil = 0;
    const READING_LINE_PX = 80;

    function setActiveButton(label) {
        if (label === state.activeGroup) return;
        state.activeGroup = label;
        document.querySelectorAll('.group-jump').forEach((b) => {
            b.classList.toggle('active', b.dataset.group === label);
        });
    }

    function scrollToGroup(label) {
        const el = document.querySelector(`.settings-group[data-group="${cssEscape(label)}"]`);
        const scroller = document.querySelector('.content-scroll');
        if (!el || !scroller) return;
        const elTop = el.getBoundingClientRect().top;
        const scrollerTop = scroller.getBoundingClientRect().top;
        const offsetWithinScroller = elTop - scrollerTop + scroller.scrollTop;
        // 32px breathing room so the section header sits comfortably
        // below the top-bar instead of butting up against it.
        const target = Math.max(0, offsetWithinScroller - 32);
        scroller.scrollTo({top: target, behavior: 'smooth'});
        flashSection(el);
        // Win against the spy: the user's click wins even if the resulting
        // scroll position would normally activate a different section.
        setActiveButton(label);
        suppressSpyUntil = Date.now() + 1500;
    }

    function flashSection(el) {
        // Brief tint so the user sees the jump landed on the right section.
        // Re-trigger the animation if the class is already present
        // (consecutive clicks on the same nav item).
        el.classList.remove('flash-highlight');
        // Force reflow so the animation restarts on re-add.
        void el.offsetWidth;
        el.classList.add('flash-highlight');
    }

    function cssEscape(s) {
        return String(s).replace(/"/g, '\\"');
    }

    function updateActiveSection() {
        if (Date.now() < suppressSpyUntil) return;
        const scroller = document.querySelector('.content-scroll');
        if (!scroller) return;
        const sRect = scroller.getBoundingClientRect();
        const sections = Array.from(document.querySelectorAll('.settings-group'))
            .filter((g) => !g.classList.contains('hidden'));
        if (!sections.length) return;

        const readingLine = sRect.top + READING_LINE_PX;

        // Primary: last section whose top has crossed the reading line.
        let active = null;
        sections.forEach((g) => {
            if (g.getBoundingClientRect().top <= readingLine + 4) active = g;
        });

        // Fallback when we're at max scroll: short later sections that
        // couldn't physically be scrolled past the line still need to be
        // select-able. Pick whichever section's top is closest to (just
        // below) the line.
        const atMax = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 4;
        if (atMax) {
            let nearestBelow = null;
            let nearestDist = Infinity;
            sections.forEach((g) => {
                const dist = g.getBoundingClientRect().top - readingLine;
                if (dist > 0 && dist < nearestDist) {
                    nearestDist = dist;
                    nearestBelow = g;
                }
            });
            if (nearestBelow) active = nearestBelow;
        }

        if (!active) active = sections[0];
        setActiveButton(active.dataset.group);
    }

    // ---------- UI plumbing ----------
    function bindUI() {
        const search = document.getElementById('settings-search');
        const clear = document.getElementById('clear-search');
        if (search) {
            search.addEventListener('input', () => {
                state.search = search.value.trim().toLowerCase();
                if (clear) clear.classList.toggle('hidden', !state.search);
                applySearchFilter();
            });
        }
        if (clear && search) {
            clear.addEventListener('click', () => {
                search.value = '';
                state.search = '';
                clear.classList.add('hidden');
                applySearchFilter();
            });
        }

        const saveBtn = document.getElementById('save-btn');
        if (saveBtn) saveBtn.addEventListener('click', () => onSave());
        const discardBtn = document.getElementById('discard-btn');
        if (discardBtn) discardBtn.addEventListener('click', onDiscard);
        // Let the shared nav switcher consult us before leaving with unsaved edits.
        window.navBeforeLeave = guardUnsavedNavigation;

        const scroller = document.querySelector('.content-scroll');
        if (scroller) scroller.addEventListener('scroll', updateActiveSection);

        document.addEventListener('keydown', (e) => {
            if (e.key === '/' && document.activeElement !== search) {
                e.preventDefault();
                if (search) search.focus();
            } else if ((e.metaKey || e.ctrlKey) && e.key === 's') {
                e.preventDefault();
                onSave();
            }
        });
    }

    function onDomReady() {
        domReady = true;
        bindUI();
        // Dropdown nav: wire from the shared switcher once the channel resolves
        // so it has the live NavBridge. See ankimon_items_web/nav-switcher.js.
        initChannel(() => {
            if (window.wireNavSwitcher) window.wireNavSwitcher(nav);
        });
        applyPendingInitialize();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', onDomReady);
    } else {
        onDomReady();
    }
})();
