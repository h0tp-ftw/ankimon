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
        activeGroup: null,
        page: null,
        activeKey: null,
        settings: new Map(),
        rows: new Map(),
    };

    let bridge = null;
    let nav = null;
    let unsavedGuardOpen = false;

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
        new QWebChannel(qt.webChannelTransport, function (channel) {
            bridge = channel.objects && channel.objects.settings;
            nav = channel.objects && channel.objects.nav;
            window.bridge = bridge;
            window.nav = nav;
            cb(bridge);
        });
    }

    window.initializeSettings = function (data) {
        state.data = data || {groups: []};
        state.edits = {};  // fresh data resets dirty state
        state.explicitHudOverrides.clear();
        state.explicitGifOverrides.clear();
        renderAll();
    };

    // The original labels also identify settings in the native window and
    // player guides. Keep them as search terms alongside the menu wording.
    const MENU_LABELS = {
        'trainer.name': 'Trainer name',
        'misc.show_tip_on_startup': 'Daily tip',
        'misc.ssh': 'Check for updates',
        'misc.YouShallNotPass_Ankimon_News': 'Hide news at startup',
        'misc.developer_mode': 'Developer mode',
        'misc.discord_rich_presence': 'Discord activity',
        'misc.discord_rich_presence_text': 'Activity text',
        'trainer.xp_share_mode': 'XP Share',
        'battle.cards_per_round': 'Cards per round',
        'battle.review_based_damage': 'Review-based damage',
        'battle.ignore_learning_cards': 'Ignore learning grades',
        'battle.heal_on_swap': 'Heal on switch',
        'battle.hp_regeneration': 'HP recovery',
        'controls.allow_to_choose_moves': 'Choose moves',
        'misc.remove_level_cap': 'Remove level cap',
        'battle.automatic_battle': 'When a wild Pokémon faints',
        'battle.auto_catch_scope': 'Count as collected',
        'battle.team_level_gap': 'Team level gap',
        'battle.auto_catch_wishlist': 'Catch wishlist',
        '__chips__always_catch_tiers': 'Always catch',
        'evolution.friendship_time_enabled': 'Friendship evolutions',
        'evolution.count_missed_move_uses': 'Count missed moves',
        'evolution.timezone_auto': 'Use device time zone',
        'evolution.timezone_offset': 'UTC offset',
        'controls.defeat_key': 'Flee or defeat',
        'controls.catch_key': 'Items or catch',
        'controls.team_cycle_key': 'Next teammate',
        'controls.key_for_opening_closing_ankimon': 'Open or close Ankimon',
        'gui.team_deck_view': 'Team on deck overview',
        'gui.animate_time': 'Hit animation',
        'gui.gif_in_collection': 'Animated sprites',
        'gui.show_sprites_across_ankimon': 'Show sprites',
        'gui.show_mainpkmn_in_reviewer': 'Battle layout',
        'gui.hud_hidden_on_startup': 'Start with HUD hidden',
        'controls.pokemon_buttons': 'Action buttons',
        'controls.shortcut_labels': 'Shortcut labels',
        'gui.review_hp_bar_thickness': 'HP bar thickness',
        'gui.reviewer_image_gif': 'Animated Pokémon',
        'gui.view_main_front': 'Face forward',
        'gui.xp_bar_location': 'XP bar',
        'gui.show_reviewer_popups': 'Review pop-ups',
        'gui.battle_log_position': 'Battle log',
        'gui.show_missed_and_blocked_attacks': 'Missed and blocked attacks',
        'gui.reviewer_text_message_box_time': 'Message duration',
        'gui.pop_up_dialog_message_on_defeat': 'Defeat alert',
        'gui.pop_up_dialog_message_on_encounter': 'Rare encounter alert',
        'gui.pop_up_dialog_message_on_item': 'Item alert',
        '__chips__hud_element_toggles': 'Visible elements',
        'audio.sound_effects': 'Sound effects',
        'audio.sounds': 'Pokémon cries',
        'audio.battle_sounds': 'Battle cries',
        'battle.daily_average': 'Daily review goal',
        'battle.card_max_time': 'Answer time goal',
        'trainer.cash_reward_amount': 'Cash per reward',
        'trainer.cash_reward_interval': 'Cards per reward',
        'misc.active_region': 'Active region',
        '__chips__enabled_generations': 'Enabled generations',
        'mobile.enabled': 'Mobile and web reviews',
        'mobile.resolution_mode': 'Synced battles',
        'misc.leaderboard': 'Sync leaderboard',
        'leaderboard.api_key': 'API key',
    };

    const ICONS = {
        'General': 'poke-ball',
        'Battle': 'great-ball',
        'Styling': 'prism-scale',
        'HUD and Reviewer': 'scope-lens',
        'Sound': 'soothe-bell',
        'Study': 'red-card',
        'Generations': 'master-ball',
        'Mobile Reviews': 'elixir',
        'Leaderboard': 'amulet-coin',
        'trainer.xp_share_mode': 'exp-share',
        'battle.cards_per_round': 'red-card',
        'battle.review_based_damage': 'power-bracer',
        'battle.ignore_learning_cards': 'expert-belt',
        'battle.heal_on_swap': 'potion',
        'battle.hp_regeneration': 'leftovers',
        'controls.allow_to_choose_moves': 'choice-band',
        'misc.remove_level_cap': 'lucky-egg',
        'battle.smart_battle': 'black-belt',
        'battle.auto_catch_wishlist': 'heart-scale',
        'evolution.friendship_time_enabled': 'heart-scale',
        'evolution.timezone_auto': 'dawn-stone',
        'trainer.cash_reward_amount': 'amulet-coin',
    };

    const WARNINGS = {
        'controls.allow_to_choose_moves': 'Half XP',
        'battle.smart_battle': 'Half XP',
        'misc.ssh': 'Restart Anki',
        'controls.key_for_opening_closing_ankimon': 'Restart Anki',
    };

    // [parent, required value, dependent]. Search keeps the parent reachable.
    const DEPENDENCIES = [
        ['battle.automatic_battle', 3, 'battle.auto_catch_scope'],
        ['battle.smart_battle', true, 'battle.team_level_gap'],
        ['evolution.timezone_auto', false, 'evolution.timezone_offset'],
        ['mobile.enabled', true, 'mobile.resolution_mode'],
    ];

    function menuLabel(setting) {
        return MENU_LABELS[setting.key] || setting.label;
    }

    function sectionLabel(group) {
        if (group === 'HUD and Reviewer') return 'HUD & reviewer';
        if (group === 'Mobile Reviews') return 'Mobile reviews';
        return group;
    }

    function setIcon(image, name) {
        if (image.dataset.icon === name) return;
        image.dataset.icon = name;
        image.onerror = () => image.classList.add('hidden');
        image.classList.remove('hidden');
        image.src = '../user_files/sprites/items/' + name + '.png';
    }

    function button(className, label, click) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = className;
        btn.textContent = label;
        btn.addEventListener('click', click);
        return btn;
    }

    function pagesFor(group) {
        const pages = group.subgroups || [];
        if (!pages.length) return [{label: '', settings: group.settings}];
        if (!group.settings?.length) return pages;
        return [{label: 'General', settings: group.settings}, ...pages];
    }

    // Build the form once per settings payload. Page changes and search only
    // hide rows, so keyboard focus and unfinished edits stay on their controls.
    function renderAll() {
        const groups = state.data.groups || [];
        state.settings.clear();
        state.rows.clear();
        const jumps = document.getElementById('group-jumps');
        const select = document.getElementById('section-select');
        const tabs = document.getElementById('section-tabs');
        jumps.replaceChildren();
        select.replaceChildren();
        tabs.replaceChildren();
        const content = document.createDocumentFragment();
        for (const group of groups) {
            const title = sectionLabel(group.label);
            const pages = pagesFor(group);
            const jump = button('group-jump', title, () => openPage(group.label));
            jump.dataset.group = group.label;
            const icon = document.createElement('img');
            icon.alt = '';
            icon.className = 'icon-item-sprite';
            setIcon(icon, ICONS[group.label] || 'x-speed');
            jump.prepend(icon);
            jumps.appendChild(jump);
            select.add(new Option(title, group.label));
            for (const page of pages) {
                if (pages.length > 1) {
                    const tab = button('section-tab', page.label, () => openPage(group.label, page.label));
                    tab.dataset.group = group.label;
                    tab.dataset.page = page.label;
                    tabs.appendChild(tab);
                }
                const section = document.createElement('section');
                section.className = 'settings-group';
                section.dataset.group = group.label;
                section.dataset.page = page.label;
                const heading = document.createElement('h3');
                heading.textContent = [title, page.label].filter(Boolean).join(' / ');
                section.appendChild(heading);
                for (const setting of page.settings || []) {
                    state.settings.set(setting.key, setting);
                    for (const chip of setting.chips || []) state.settings.set(chip.key, chip);
                    const row = buildSettingRow(setting);
                    state.rows.set(setting.key, row);
                    section.appendChild(row);
                }
                content.appendChild(section);
            }
        }
        document.getElementById('settings-content').replaceChildren(content);
        updateHudStylingDependentUi();
        const group = groups.find(g => g.label === state.activeGroup) || groups[0];
        state.activeGroup = group?.label;
        const pages = group ? pagesFor(group) : [];
        if (!pages.some(p => p.label === state.page)) state.page = pages[0]?.label;
        applySearchFilter();
        updateDirtyUI();
    }

    function buildSettingRow(setting) {
        const row = document.createElement('div');
        row.className = 'setting-row';
        row.dataset.key = setting.key;
        row.classList.toggle('wide', ['chips', 'wishlist'].includes(setting.type));
        if (setting.options?.some(o => (o.menu_label || o.label).length > 10)) row.classList.add('long-choice');
        const info = document.createElement('div');
        info.className = 'setting-info';
        const label = button('setting-label', menuLabel(setting), () => selectRow(row));
        label.setAttribute('aria-controls', 'setting-help');
        info.appendChild(label);
        if (WARNINGS[setting.key]) {
            const warning = document.createElement('span');
            warning.className = 'setting-warning';
            warning.textContent = WARNINGS[setting.key];
            info.appendChild(warning);
        }
        if (state.data.dev_mode) {
            const key = document.createElement('span');
            key.className = 'setting-key';
            key.textContent = setting.key;
            info.appendChild(key);
        }
        const control = document.createElement('div');
        control.className = 'setting-control';
        control.appendChild(buildControl(setting));
        const input = control.querySelector('input');
        if (input) input.setAttribute('aria-label', menuLabel(setting));
        row.append(info, control);
        if (setting.note?.html) row.appendChild(buildSettingNote(setting.note));
        row.dataset.search = normalize([
            menuLabel(setting), setting.label, setting.description, WARNINGS[setting.key],
            state.data.dev_mode ? setting.key : '',
            ...(setting.options || []).map(o => [o.label, o.menu_label, o.description].join(' ')),
            ...(setting.chips || []).map(c => c.label),
        ].join(' '));
        return row;
    }

    function buildControl(setting) {
        if (setting.key === 'battle.cards_per_round') return buildNumberInput(setting);
        switch (setting.type) {
            case 'range':
                return buildVolume(setting);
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
        });
        return input;
    }

    function buildWishlistControl(setting) {
        if (setting.names) {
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
        input.placeholder = 'Search Pokémon name…';

        const addBtn = document.createElement('button');
        addBtn.type = 'button';
        addBtn.className = 'wishlist-add-btn';
        addBtn.textContent = 'Add';
        addBtn.title = 'Add top search result';

        const chooseBtn = document.createElement('button');
        chooseBtn.type = 'button';
        chooseBtn.className = 'wishlist-choose-btn';
        chooseBtn.textContent = 'Choose from Caught…';
        chooseBtn.title = 'Open dialog to select from caught Pokémon';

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
        let caughtPokemon = [];

        function getIds() {
            return (currentValue(setting) || []).map(Number);
        }

        function togglePokemon(id, name) {
            const current = getIds();
            let next;
            if (current.includes(id)) {
                next = current.filter((v) => v !== id);
            } else {
                (state._wishlistNames = state._wishlistNames || {})[id] = name;
                next = [...current, id];
            }
            setEdit(setting.key, next);
            renderChips();
            updateDirtyUI();

            if (activeModalGrid) {
                renderModalGrid(activeModalGrid);
            }
        }

        function addPokemon(id, name) {
            const current = getIds();
            if (!current.includes(id)) {
                (state._wishlistNames = state._wishlistNames || {})[id] = name;
                const next = [...current, id];
                setEdit(setting.key, next);
                renderChips();
                updateDirtyUI();

                if (activeModalGrid) {
                    renderModalGrid(activeModalGrid);
                }
            }
            input.value = '';
            dropdown.innerHTML = '';
            dropdown.classList.add('hidden');
        }

        function renderChips() {
            chipList.innerHTML = '';
            const ids = getIds();
            if (ids.length === 0) {
                const empty = document.createElement('span');
                empty.className = 'wishlist-empty';
                empty.textContent = 'No Pokémon added yet.';
                chipList.appendChild(empty);
                return;
            }
            ids.forEach((id) => {
                const chip = document.createElement('span');
                chip.className = 'wishlist-chip';
                const cached = (state._wishlistNames = state._wishlistNames || {});
                chip.textContent = cached[id] ? `${cached[id]} (#${id})` : `#${id}`;
                const x = document.createElement('button');
                x.type = 'button';
                x.textContent = '×';
                x.className = 'wishlist-chip-remove';
                x.title = 'Remove';
                x.addEventListener('click', () => {
                    const next = getIds().filter((v) => v !== id);
                    setEdit(setting.key, next);
                    renderChips();
                    updateDirtyUI();

                    if (activeModalGrid) {
                        renderModalGrid(activeModalGrid);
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
                    opt.addEventListener('click', () => addPokemon(r.id, r.name));
                    dropdown.appendChild(opt);
                });
            });
        };

        const handleAddTopResult = () => {
            const q = input.value.trim();
            if (q.length < 2) return;

            if (lastResults.length > 0 && lastResults[0].name.toLowerCase().includes(q.toLowerCase())) {
                addPokemon(lastResults[0].id, lastResults[0].name);
                return;
            }

            if (!bridge || !bridge.searchPokemon) return;
            clearTimeout(searchTimer);
            bridge.searchPokemon(q, (res) => {
                const results = (res && res.results) || [];
                if (results.length > 0) {
                    addPokemon(results[0].id, results[0].name);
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
            if (caughtPokemon.length === 0) {
                const empty = document.createElement('div');
                empty.className = 'wishlist-suggestions-empty';
                empty.textContent = 'No caught Pokémon found.';
                grid.appendChild(empty);
                return;
            }
            const activeIds = getIds();
            caughtPokemon.forEach((p) => {
                const isInWishlist = activeIds.includes(p.id);

                const card = document.createElement('div');
                card.className = `wishlist-suggestion-card${isInWishlist ? ' in-wishlist' : ''}`;
                card.title = `${p.name} (#${p.id})`;

                const img = document.createElement('img');
                img.className = 'wishlist-suggestion-sprite';
                img.src = `../user_files/sprites/front_default/${p.id}.png`;
                img.onerror = () => {
                    img.onerror = null;
                    img.src = '../user_files/sprites/front_default/0.png';
                };

                const nameLbl = document.createElement('div');
                nameLbl.className = 'wishlist-suggestion-name';
                nameLbl.textContent = p.name;

                card.append(img, nameLbl);
                card.addEventListener('click', () => togglePokemon(p.id, p.name));
                grid.appendChild(card);
            });
        }

        function openCaughtModal() {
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
            title.textContent = 'Select from Caught Pokémon';

            const closeBtn = document.createElement('button');
            closeBtn.type = 'button';
            closeBtn.className = 'wishlist-modal-close';
            closeBtn.textContent = '×';
            closeBtn.title = 'Close';

            const close = () => {
                backdrop.remove();
                activeModalBackdrop = null;
                activeModalGrid = null;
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
            subtitle.textContent = 'Toggle Pokémon below to add them to your Always-Catch Wishlist:';

            const grid = document.createElement('div');
            grid.className = 'wishlist-suggestions-grid';
            activeModalGrid = grid;

            body.append(subtitle, grid);
            content.append(header, body);
            backdrop.append(content);
            document.body.appendChild(backdrop);

            if (bridge && bridge.getCaughtPokemon) {
                bridge.getCaughtPokemon((res) => {
                    caughtPokemon = (res && res.results) || [];
                    renderModalGrid(grid);
                });
            } else {
                renderModalGrid(grid);
            }
        }

        chooseBtn.addEventListener('click', openCaughtModal);

        // Keep the input focused until a suggestion receives its click.
        dropdown.addEventListener('mousedown', e => e.preventDefault());
        wrap.addEventListener('focusout', (e) => {
            if (!searchRow.contains(e.relatedTarget)) {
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
            btn.setAttribute('aria-pressed', String(!!current && !eventOnly));
            if (eventOnly) {
                btn.setAttribute('aria-disabled', 'true');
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
                if (HUD_TOGGLE_AUTO_SYNC_KEYS.includes(chip.key)) {
                    state.explicitHudOverrides.add(chip.key);
                }
                setEdit(chip.key, now);
                btn.classList.toggle('active', now);
                btn.setAttribute('aria-pressed', String(now));
                if (chip.key === 'gui.hud_styling') {
                    updateHudStylingDependentUi();
                }
                updateDirtyUI();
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

    function stepper(setting, control, step) {
        const wrap = document.createElement('div');
        wrap.className = 'setting-stepper';
        for (const direction of [-1, 1]) {
            const action = direction < 0 ? 'Previous' : 'Next';
            const arrow = button('step-' + action.toLowerCase(), '', () => step(direction));
            arrow.setAttribute('aria-label', action + ' value for ' + menuLabel(setting));
            // The value itself is a single tab stop. Left/right do the same
            // work as the two pointer targets.
            arrow.tabIndex = -1;
            wrap.appendChild(arrow);
            if (direction < 0) wrap.appendChild(control);
        }
        return wrap;
    }

    function buildToggle(setting) {
        const toggle = button('setting-toggle', '', () => {
            const nextValue = !getSettingValue(setting.key);
            setEdit(setting.key, nextValue);
            if (setting.key === 'gui.show_sprites_across_ankimon') {
                state.explicitHudOverrides.clear();
                syncHudTogglesForSpriteVisibility();
                HUD_TOGGLE_AUTO_SYNC_KEYS.forEach(refreshBooleanControl);
            } else if (setting.key === 'gui.gif_in_collection') {
                state.explicitGifOverrides.clear();
                syncGifTogglesForGifVisibility();
                GIF_TOGGLE_AUTO_SYNC_KEYS.forEach(refreshBooleanControl);
            } else {
                if (HUD_TOGGLE_AUTO_SYNC_KEYS.includes(setting.key)) {
                    state.explicitHudOverrides.add(setting.key);
                }
                if (GIF_TOGGLE_AUTO_SYNC_KEYS.includes(setting.key)) {
                    state.explicitGifOverrides.add(setting.key);
                }
            }
            paintToggle(toggle, nextValue);
            afterChoice(setting);
        });
        toggle.setAttribute('role', 'switch');
        toggle.setAttribute('aria-label', menuLabel(setting));
        paintToggle(toggle, currentValue(setting));
        return stepper(setting, toggle, () => toggle.click());
    }

    function paintToggle(toggle, value) {
        toggle.setAttribute('aria-checked', String(value));
        toggle.textContent = value ? 'On' : 'Off';
    }

    function afterChoice(setting) {
        const dependency = DEPENDENCIES.find(([parent]) => parent === setting.key);
        if (dependency) {
            const [, required, child] = dependency;
            // Keep valid edits. Don't trap an unfinished number in a field
            // the user just disabled and can no longer reach.
            const invalid = state.rows.get(child)?.querySelector('[aria-invalid="true"]');
            if (invalid && currentValue(setting) !== required) {
                delete state.edits[child];
                invalid.value = getSettingValue(child);
                invalid.removeAttribute('aria-invalid');
            }
            applySearchFilter();
        }
        const row = state.rows.get(setting.key);
        if (!row.classList.contains('hidden')) selectRow(row);
        updateDirtyUI();
    }

    function refreshBooleanControl(key) {
        const value = !!getSettingValue(key);
        const chip = document.querySelector(`.setting-chip[data-key="${key}"]`);
        if (chip) {
            chip.classList.toggle('active', value);
            chip.setAttribute('aria-pressed', String(value));
        }
        const toggle = state.rows.get(key)?.querySelector('.setting-toggle');
        if (toggle) paintToggle(toggle, value);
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
        const select = document.createElement('select');
        select.className = 'setting-select';
        select.setAttribute('aria-label', menuLabel(setting));
        const current = currentValue(setting);
        const options = setting.options || [];
        for (const option of options) {
            const value = option.value == null ? '__null__' : String(option.value);
            const selected = String(option.value) === String(current);
            select.add(new Option(option.menu_label || option.label, value, false, selected));
        }
        // A custom or newer saved value must never look like the first option.
        if (!options.some(o => String(o.value) === String(current))) {
            select.add(new Option(String(current ?? 'Unknown'), '', false, true));
            select.lastElementChild.disabled = true;
        }
        select.addEventListener('change', () => {
            const option = options[select.selectedIndex];
            if (!option) return;
            const value = String(option.value) === String(setting.value) ? setting.value : option.value;
            setEdit(setting.key, value);
            afterChoice(setting);
        });
        if (options.length > 4) return select;
        return stepper(setting, select, direction => {
            const index = select.selectedIndex;
            const start = index >= options.length && direction > 0 ? -1 : index;
            select.selectedIndex = (start + direction + options.length) % options.length;
            select.dispatchEvent(new Event('change', {bubbles: true}));
        });
    }

    function buildVolume(setting) {
        const wrap = document.createElement('div');
        wrap.className = 'volume-control';
        const slider = document.createElement('input');
        slider.type = 'range';
        slider.min = 0;
        slider.max = 100;
        slider.value = Math.round(currentValue(setting) * 100);
        const output = document.createElement('output');
        output.textContent = slider.value + '%';
        slider.addEventListener('input', () => {
            output.textContent = slider.value + '%';
            setEdit(setting.key, Number(slider.value) / 100);
            updateDirtyUI();
        });
        wrap.append(slider, output);
        return wrap;
    }

    function buildNumberInput(setting) {
        const input = document.createElement('input');
        const cards = setting.key === 'battle.cards_per_round';
        const decimal = setting.type === 'float' || setting.key === 'evolution.timezone_offset';
        input.type = 'text';  // Also accepts ranges such as 1-3.
        input.className = 'setting-input numeric';
        input.value = currentValue(setting);
        input.addEventListener('input', () => {
            const text = input.value.trim();
            const raw = cards ? text.replace(/\s*[-–]\s*/g, '-') : text;
            const valid = cards
                ? /^[1-9]\d*(-[1-9]\d*)?$/.test(raw)
                : raw !== '' && (decimal ? Number.isFinite(Number(raw)) : Number.isInteger(Number(raw)));
            input.setAttribute('aria-invalid', String(!valid));
            const value = valid && !(cards && raw.includes('-')) ? Number(raw) : raw;
            setEdit(setting.key, value);
            updateDirtyUI();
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
        const original = state.settings.get(key);
        if (!original) return;
        if (deepEqual(original.value, value)) {
            delete state.edits[key];
        } else {
            state.edits[key] = value;
        }
    }

    function getSettingValue(key) {
        if (Object.prototype.hasOwnProperty.call(state.edits, key)) {
            return state.edits[key];
        }
        const setting = state.settings.get(key);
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
            // Both names should find the same row after Styling changes.
            capturedStateToggle.closest('.setting-row').dataset.alias = 'captured state';
        }
    }

    function deepEqual(a, b) {
        if (a === b) return true;
        if (typeof a !== typeof b) return false;
        return JSON.stringify(a) === JSON.stringify(b);
    }

    function updateDirtyUI() {
        const n = Object.keys(state.edits).length;
        const save = document.getElementById('save-btn');
        save.disabled = n === 0;
        save.textContent = n ? 'Save (' + n + ')' : 'Save changes';
        document.getElementById('discard-btn').classList.toggle('hidden', !n);
        document.getElementById('save-status').textContent = n ? n + ' unsaved' : 'All saved';
        for (const [key, row] of state.rows) {
            const setting = state.settings.get(key);
            const changed = key in state.edits || setting.chips?.some(c => c.key in state.edits);
            row.classList.toggle('dirty', !!changed);
        }
    }

    function selectRow(row) {
        const previous = state.rows.get(state.activeKey);
        if (previous !== row) previous?.classList.remove('current');
        state.activeKey = row?.dataset.key;
        const help = document.getElementById('setting-help');
        help.classList.toggle('hidden', !row);
        if (!row) return;
        row.classList.add('current');
        const setting = state.settings.get(state.activeKey);
        const value = currentValue(setting);
        const option = setting.options?.find(o => String(o.value) === String(value));
        const description = option?.description || setting.description || menuLabel(setting);
        const [main, detail = ''] = description.split('\n');
        document.getElementById('help-text').textContent = main;
        document.getElementById('help-detail').textContent = detail;
        const group = row.closest('.settings-group').dataset.group;
        setIcon(help.querySelector('img'), ICONS[setting.key] || ICONS[group] || 'x-speed');
    }

    function openPage(group, page) {
        const target = state.data.groups.find(g => g.label === group);
        if (!target) return;
        state.activeGroup = group;
        state.page = page ?? pagesFor(target)[0].label;
        setSearch('');
    }

    function normalize(text) {
        return text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[-_.]/g, ' ');
    }

    function setSearch(text) {
        const input = document.getElementById('settings-search');
        if (input.value !== text) input.value = text;
        state.search = normalize(text.trim());
        document.getElementById('clear-search').classList.toggle('hidden', !text);
        applySearchFilter(true);
        document.querySelector('.content-scroll').scrollTop = 0;
    }

    function applySearchFilter(resetSelection = false) {
        const search = state.search;
        const group = state.activeGroup;
        document.getElementById('section-title').textContent = search ? 'Search results' : sectionLabel(group);
        document.getElementById('section-select').value = group;
        document.querySelectorAll('.group-jump').forEach(btn => {
            btn.setAttribute('aria-current', String(!search && btn.dataset.group === group));
        });
        document.querySelectorAll('.section-tab').forEach(tab => {
            tab.classList.toggle('hidden', !!search || tab.dataset.group !== group);
            tab.setAttribute('aria-current', String(tab.dataset.page === state.page));
        });

        const hits = new Set();
        const words = search.split(/\s+/);
        for (const [key, row] of state.rows) {
            const section = row.closest('.settings-group');
            const {group: name, page} = section.dataset;
            const onPage = name === group && page === state.page;
            const terms = [row.dataset.search, row.dataset.alias, normalize(name + ' ' + page)].join(' ');
            if (search ? words.every(word => terms.includes(word)) : onPage) hits.add(key);
        }
        for (const [parent, required, child] of DEPENDENCIES) {
            if (!state.rows.has(parent)) continue;
            if (hits.has(child)) hits.add(parent);
            if (getSettingValue(parent) !== required) hits.delete(child);
            else if (hits.has(parent) && state.rows.has(child)) hits.add(child);
        }
        for (const [key, row] of state.rows) {
            row.classList.toggle('hidden', !hits.has(key));
        }
        document.querySelectorAll('.settings-group').forEach(section => {
            section.classList.toggle('hidden', !section.querySelector('.setting-row:not(.hidden)'));
            section.querySelector('h3').classList.toggle('hidden', !search);
        });
        document.getElementById('settings-empty').classList.toggle('hidden', hits.size > 0);
        // Use document order even if a matching child added its parent later.
        const active = !resetSelection && hits.has(state.activeKey)
            ? state.rows.get(state.activeKey)
            : document.querySelector('.setting-row:not(.hidden)');
        selectRow(active);
    }

    // ---------- Save ----------
    function onSave(onDone) {
        // onDone (optional) fires only after a successful save/no-op, so
        // callers like the unsaved-changes guard can chain navigation.
        const done = typeof onDone === 'function' ? onDone : null;
        if (!bridge) { if (done) done(); return; }
        const invalid = document.querySelector('.setting-input[aria-invalid="true"]');
        if (invalid) {
            // An unfinished edit can be on another tab or outside the search.
            const {group, page} = invalid.closest('.settings-group').dataset;
            openPage(group, page);
            invalid.focus();
            const row = invalid.closest('.setting-row');
            selectRow(row);
            const key = row.dataset.key;
            showToast(key === 'battle.cards_per_round'
                ? 'Enter a number or range, like 2 or 1-3.'
                : 'Check the number for ' + menuLabel(state.settings.get(key)) + '.', true);
            return;
        }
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
                if (adj) showToast(result.message + '\n' + adj);
                // Re-fetch fresh data so the UI reflects what was actually
                // persisted (including any clamping).
                bridge.getSettings(function (fresh) {
                    if (fresh) window.initializeSettings(fresh);
                    if (!adj) confirmAction('Saved');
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
            state.explicitGifOverrides.clear();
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
        state.explicitGifOverrides.clear();
        renderAll();
        confirmAction('Discarded');
    }

    // A routine confirmation should never cover the selected setting or its help.
    function confirmAction(message) {
        const save = document.getElementById('save-btn');
        if (!save.disabled) return;
        document.getElementById('toast').classList.remove('visible');
        save.textContent = message;
        clearTimeout(save._timer);
        save._timer = setTimeout(() => {
            if (save.disabled) save.textContent = 'Save changes';
        }, 1800);
    }

    function showToast(message, isError, isHudBarsNotice) {
        if (!message) return;
        const toast = document.getElementById('toast');
        toast.textContent = message;
        toast.classList.toggle('error', !!isError);
        toast.classList.toggle('hud-bars-notice', !!isHudBarsNotice);
        toast.classList.add('visible');
        clearTimeout(toast._timer);
        toast._timer = setTimeout(() => toast.classList.remove('visible'), 2800);
    }

    // Arrow navigation is local to Settings. Text fields, sliders, long
    // dropdowns and open dialogs keep their own editing/navigation keys.
    function onKeyDown(event) {
        if (event.defaultPrevented || event.isComposing || !state.data
            || document.querySelector('.wishlist-modal-backdrop')
            || !document.getElementById('nav-menu').classList.contains('hidden')) return;
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
            event.preventDefault();
            onSave();
            return;
        }
        if (event.metaKey || event.ctrlKey || event.altKey) return;
        const search = document.getElementById('settings-search');
        const target = document.activeElement;
        if (event.key === 'Escape' && state.search && !target.matches('.setting-input, select')) {
            event.preventDefault();
            setSearch('');
            search.focus();
            return;
        }
        if (target.matches('input') && !(target === search && event.key === 'ArrowDown')) return;
        if (event.key === '/') {
            event.preventDefault();
            search.focus();
            search.select();
            return;
        }
        if (target.matches('select') && !target.closest('.setting-stepper')) return;
        const focused = target.closest('.setting-row');
        const row = state.rows.get(state.activeKey);
        if (!row) return;
        if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
            if (!focused && target !== document.body && target !== search) return;
            event.preventDefault();
            const rows = Array.from(document.querySelectorAll('.setting-row:not(.hidden)'));
            const offset = event.key === 'ArrowUp' ? -1 : 1;
            const index = target === search ? 0 : (rows.indexOf(row) + offset + rows.length) % rows.length;
            const next = rows[index];
            selectRow(next);
            next.querySelector('.setting-label').focus({preventScroll: true});
            next.scrollIntoView({block: 'nearest'});
        } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
            if ((!focused && target !== document.body) || target.closest('.setting-chips')) return;
            const arrow = row.querySelector(event.key === 'ArrowLeft' ? '.step-previous' : '.step-next');
            if (arrow) {
                event.preventDefault();
                if (focused !== row) row.querySelector('.setting-label').focus();
                arrow.click();
            }
        } else if (event.key === 'Enter' && target.matches('.setting-label')) {
            event.preventDefault();
            const primary = focused.querySelector('.setting-toggle, select, input, .setting-chip');
            primary?.focus();
        }
    }

    function bindUI() {
        const search = document.getElementById('settings-search');
        search.addEventListener('input', () => setSearch(search.value));
        document.getElementById('clear-search').addEventListener('click', () => {
            setSearch('');
            search.focus();
        });
        document.getElementById('section-select').addEventListener('change', e => openPage(e.target.value));
        document.getElementById('save-btn').addEventListener('click', () => onSave());
        document.getElementById('discard-btn').addEventListener('click', onDiscard);
        window.navBeforeLeave = guardUnsavedNavigation;

        const list = document.getElementById('settings-content');
        const highlight = e => {
            const row = e.target.closest('.setting-row');
            if (row && row.dataset.key !== state.activeKey) selectRow(row);
        };
        list.addEventListener('focusin', highlight);
        list.addEventListener('pointerdown', highlight);
        list.addEventListener('pointermove', e => {
            if (e.pointerType === 'mouse' && !e.buttons) highlight(e);
        });
        document.addEventListener('keydown', onKeyDown);
    }

    document.addEventListener('DOMContentLoaded', () => {
        bindUI();
        // Dropdown nav: wire from the shared switcher once the channel resolves
        // so it has the live NavBridge. See ankimon_items_web/nav-switcher.js.
        initChannel(() => {
            if (window.wireNavSwitcher) window.wireNavSwitcher(nav);
        });
    });
})();
