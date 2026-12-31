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
        activeKey: null,      // row with the cursor
        partKey: null,        // switch under the mouse or keyboard in the HUD picture
        settings: new Map(),
        rows: new Map(),
    };

    let bridge = null;
    let nav = null;
    let unsavedGuardOpen = false;

    // What Show Sprites mirrors depends on Styling: on, the markers are
    // pictures, so they follow it; off, they are text and stay as they are,
    // while the sprites and the bars follow.
    const HUD_SPRITE_SYNC_KEYS = [
        'gui.hud_player_sprite',
        'gui.hud_enemy_sprite',
        'gui.hud_xp_bar',
        'gui.hud_hp_bars',
    ];
    const HUD_MARKER_SYNC_KEYS = [
        'gui.hud_player_status_badge',
        'gui.hud_enemy_status_badge',
        'gui.hud_owned_indicator',
        'gui.hud_enemy_shiny_indicator',
        'gui.hud_player_shiny_indicator',
    ];
    // Every key Show Sprites may touch, so an edit of any of it counts as an
    // explicit override, whichever way Styling is set.
    const HUD_TOGGLE_AUTO_SYNC_KEYS = [
        'gui.hud_player_sprite',
        'gui.hud_enemy_sprite',
        'gui.hud_xp_bar',
        'gui.hud_hp_bars',
        'gui.hud_player_status_badge',
        'gui.hud_enemy_status_badge',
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
        if (state.data.show) showSetting(state.data.show);
    };

    // The original labels also identify settings in the native window and
    // player guides. Keep them as search terms alongside the menu wording.
    const MENU_LABELS = {
        'trainer.name': 'Trainer name',
        'gui.web_theme': 'Color theme',
        'misc.show_tip_on_startup': 'Daily tip',
        'misc.ssh': 'Check for updates',
        'misc.ankiweb_updates': 'AnkiWeb updates',
        'misc.YouShallNotPass_Ankimon_News': 'Hide news at startup',
        'misc.developer_mode': 'Startup backups',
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
        'battle.auto_move_replacement': 'Auto move replacement',
        'battle.automatic_battle': 'When a wild Pokémon faints',
        'battle.auto_catch_scope': 'What counts as a duplicate',
        'battle.team_level_gap': 'Team level gap',
        'battle.auto_catch_wishlist': 'Catch wishlist',
        '__chips__always_catch_tiers': 'Always catch',
        'evolution.friendship_time_enabled': 'Friendship evolutions',
        'evolution.count_missed_move_uses': 'Count missed moves',
        'evolution.timezone_auto': 'Use device time zone',
        'evolution.timezone_offset': 'UTC offset',
        '__keys__': 'Battle keys',
        'controls.defeat_key': 'Flee or defeat',
        'controls.catch_key': 'Items or catch',
        'controls.defeat_only_key': 'Manual Defeat',
        'controls.catch_only_key': 'Manual Catch',
        'controls.team_cycle_key': 'Next teammate',
        'controls.key_for_opening_closing_ankimon': 'Open or close Ankimon',
        'gui.team_deck_view': 'Team on deck overview',
        'gui.animate_time': 'Hit animation',
        'gui.ankidex_type_colors': 'Map links by type',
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
        'gui.pop_up_dialog_message_wishlist_override': 'Wishlist item alert',
        '__chips__hud_element_toggles': 'Visible elements',
        'gui.hud_status_style': 'Status style',
        'audio.sound_effects': 'Sound effects',
        'audio.sounds': 'Pokémon cries',
        'audio.battle_sounds': 'Battle cries',
        'battle.daily_average': 'Daily review goal',
        'trainer.cash_reward_amount': 'Cash per reward',
        'trainer.cash_reward_interval': 'Cards per reward',
        'gui.item_wishlist': 'Item wishlist',
        'misc.active_region': 'Active region',
        '__chips__enabled_generations': 'Enabled generations',
        'mobile.enabled': 'Mobile and web reviews',
        'mobile.resolution_mode': 'Synced battles',
        'misc.leaderboard': 'Sync leaderboard',
        'leaderboard.api_key': 'API key',
    };

    // Everyday words for each setting, so players can search for what they want
    // to happen. Names, descriptions and choices are already searchable.
    const SEARCH_WORDS = {
        'trainer.name': 'nickname rename myself player profile who am i',
        'misc.language': 'translate translation english german french spanish japanese korean chinese italian',
        'gui.web_theme': 'dark mode light mode night day white black bright appearance look style skin',
        'misc.show_tip_on_startup': 'hints help advice launch open popup',
        'misc.ssh': 'upgrade new version release internet online network connection',
        'misc.ankiweb_updates': 'upgrade release addon add-on',
        'misc.YouShallNotPass_Ankimon_News': 'announcements changelog launch open popup annoying',
        'misc.developer_mode': 'developer mode debug backup save retention testing',
        'misc.discord_rich_presence': 'status friends playing streaming privacy',
        'misc.discord_rich_presence_text': 'status quote message',
        'trainer.xp_share_mode': 'experience exp split team level up faster holder',
        'battle.cards_per_round': 'speed pace slower faster turns attack frequency how often reviews interval',
        'battle.review_based_damage': 'difficulty stronger weaker again hard good easy grades answers buttons',
        'battle.ignore_learning_cards': 'difficulty new again grades',
        'battle.heal_on_swap': 'health team restore swap change',
        'battle.hp_regeneration': 'heal healing health team restore regenerate recover rest dying dead die weak',
        'controls.allow_to_choose_moves': 'pick select manual attack fight control myself',
        'misc.remove_level_cap': 'maximum max limit 100 unlimited higher',
        'battle.auto_move_replacement': 'automatic automatically learn learning learnset moveset new attacks teach forget pick select popup prompt ask asking level up evolve',
        'battle.automatic_battle': 'auto automatically autocatch autodefeat everything afk hands free kill skip farm grind',
        'battle.auto_catch_scope': 'duplicates living dex pokedex owned already have',
        'battle.smart_battle': 'ai automatic automatically fight bot strongest best easier swap',
        'battle.team_level_gap': 'underleveled overleveled balance grind weak',
        'battle.auto_catch_wishlist': 'favorite favourite specific hunt shiny never miss list',
        '__chips__always_catch_tiers': 'auto rare legendaries mythicals special forms never miss',
        'evolution.friendship_time_enabled': 'evolve happiness day night eevee espeon umbreon',
        'evolution.count_missed_move_uses': 'evolve accuracy primeape annihilape',
        'evolution.timezone_auto': 'timezone clock day night location travel daylight savings dst',
        'evolution.timezone_offset': 'timezone clock hours gmt day night',
        'controls.defeat_key': 'hotkey keybind keyboard binding run away escape kill',
        'controls.catch_key': 'hotkey keybind keyboard binding bag ball throw capture potion',
        'controls.defeat_only_key': 'hotkey keybind keyboard binding kill faint override',
        'controls.catch_only_key': 'hotkey keybind keyboard binding ball throw capture duplicate override',
        'controls.team_cycle_key': 'hotkey keybind keyboard binding swap switch change',
        'controls.key_for_opening_closing_ankimon': 'hotkey keybind keyboard shortcut binding window',
        'controls.pokemon_buttons': 'bottom bar remove clutter flee catch',
        'controls.shortcut_labels': 'hotkey keybind keyboard hints letters clutter',
        'gui.team_deck_view': 'home main screen party decks',
        'gui.animate_time': 'shake motion movement damage lag',
        'gui.ankidex_type_colors': 'discovery map color colour colored blue plain lines sparks legendary pokedex',
        'gui.gif_in_collection': 'animation moving motion static performance slow lag laggy',
        'gui.show_sprites_across_ankimon': 'everything pictures images art text only minimal discreet stealth work distracting',
        'gui.show_mainpkmn_in_reviewer': 'position arrange both only my enemy wild pokemon turn off hud distracting',
        'gui.hud_hidden_on_startup': 'invisible minimal distracting stealth',
        'gui.review_hp_bar_thickness': 'health size bigger smaller height thin thick',
        'gui.reviewer_image_gif': 'animation moving motion static gif lag laggy',
        'gui.view_main_front': 'back side facing direction flip rotate',
        'gui.xp_bar_location': 'experience exp progress position move top bottom',
        'gui.show_reviewer_popups': 'notifications alerts messages distracting annoying spam quiet interrupt interrupted interrupting',
        'gui.battle_log_position': 'notifications messages text move covering blocking card',
        'gui.show_missed_and_blocked_attacks': 'notifications messages log',
        'gui.reviewer_text_message_box_time': 'notifications popup seconds longer shorter disappear fast slow',
        'gui.pop_up_dialog_message_on_defeat': 'notifications message kill win',
        'gui.pop_up_dialog_message_on_encounter': 'notifications message legendary spawn appear',
        'gui.pop_up_dialog_message_on_item': 'notifications message drop loot reward',
        'gui.pop_up_dialog_message_wishlist_override': 'notifications message drop loot reward wishlist item received wish',
        '__chips__hud_element_toggles': 'hide show remove clutter gender level health interface display overlay',
        'gui.hud_player_status_badge': 'condition poisoned paralyzed asleep frozen fainted badge mine own',
        'gui.hud_enemy_status_badge': 'condition poisoned paralyzed asleep frozen fainted badge wild their',
        'gui.hud_enemy_type': 'types element weakness weak strong effective matchup wild their fire water grass',
        'gui.hud_status_style': 'condition poisoned paralyzed asleep frozen fainted badge boxy label color colour text',
        'gui.battle_log_moves': 'attack attacks names text messages',
        'gui.battle_log_effects': 'damage lost gained healed missed messages',
        'audio.sound_effects': 'audio noise mute silent quiet loud',
        'audio.sounds': 'audio noise mute silent quiet loud voice',
        'audio.battle_sounds': 'audio noise mute silent quiet loud voice',
        'audio.volume': 'audio noise mute silent quiet loud louder quieter',
        'battle.daily_average': 'target reviews per day amount encounter chance odds spawn rarity legendary',
        'trainer.cash_reward_amount': 'money coins currency pokedollars income earn salary rich',
        'trainer.cash_reward_interval': 'money coins currency pokedollars income earn how often',
        'gui.item_wishlist': 'shop store mart stock daily rotation buy purchase want need favorite favourite wish waiting list bag items',
        'misc.active_region': 'kanto johto hoenn sinnoh unova kalos alola galar hisui paldea location area',
        '__chips__enabled_generations': 'gen gens old new classic only kanto johto hoenn sinnoh unova kalos alola galar paldea',
        'mobile.enabled': 'phone ios android iphone ipad ankidroid ankiweb tablet sync',
        'mobile.resolution_mode': 'phone ios android iphone ipad ankidroid ankiweb tablet replay',
        'misc.leaderboard': 'ranking rank compete compare friends online scores',
        'leaderboard.username': 'ranking account login name',
        'leaderboard.api_key': 'ranking account login password token credentials',
    };

    // Words that carry the question but not the subject.
    const FILLER = new Set((
        'a an and am are be can cant change disable do does dont enable for from get getting go have how i if in is it keep keeps '
        + 'its let lets make many me much my never of off on or please see set setting settings should so stop that the there '
        + 'this to too turn use want way what when where which why with without would you'
    ).split(' '));

    const ICONS = {
        'General': 'poke-ball',
        'Battle': 'great-ball',
        'Wild Pokémon': 'safari-ball',
        'Training': 'rare-candy',
        'HUD & reviewer': 'wide-lens',
        'Look & sound': 'prism-scale',
        'Sound': 'soothe-bell',
        'Shortcuts': 'eject-button',
        'Online': 'up-grade',
        'Mobile reviews': 'elixir',
        'Leaderboard': 'kings-rock',
        'gui.web_theme': 'sun-stone',
        'trainer.xp_share_mode': 'exp-share',
        'battle.cards_per_round': 'timer-ball',
        'battle.daily_average': 'timer-ball',
        'controls.defeat_key': 'escape-rope',
        'controls.catch_key': 'potion',
        'controls.defeat_only_key': 'muscle-band',
        'controls.catch_only_key': 'poke-ball',
        'controls.team_cycle_key': 'exp-share',
        'battle.review_based_damage': 'power-bracer',
        'battle.ignore_learning_cards': 'expert-belt',
        'battle.heal_on_swap': 'potion',
        'battle.hp_regeneration': 'leftovers',
        'controls.allow_to_choose_moves': 'choice-band',
        'misc.remove_level_cap': 'lucky-egg',
        'battle.auto_move_replacement': 'metronome',
        'battle.smart_battle': 'black-belt',
        'battle.auto_catch_wishlist': 'heart-scale',
        'evolution.friendship_time_enabled': 'heart-scale',
        'evolution.timezone_auto': 'dawn-stone',
        'gui.hud_status_style': 'burn-heal',
        'trainer.cash_reward_amount': 'nugget',
        'trainer.cash_reward_interval': 'nugget',
        'gui.item_wishlist': 'wishing-piece',
    };

    // The HUD picture's switches, with the place of each element in
    // hud-preview.png as [left, top, width, height] on a 900 by 150 canvas.
    // A fifth value is the Status Style that has the element there.
    const HUD_GROUPS = {
        'On screen': {
            'gui.hud_player_sprite': [[30, 17, 38, 51]],
            'gui.hud_enemy_sprite': [[825, 19, 42, 50]],
            'gui.reviewer_text_message_box': [[339, 68, 84, 20], [497, 68, 44, 20], [319, 94, 25, 18], [556, 94, 25, 18]],
            'gui.battle_log_moves': [[339, 68, 84, 20], [497, 68, 44, 20]],
            'gui.battle_log_effects': [[319, 94, 25, 18], [556, 94, 25, 18]],
            'gui.hud_styling': [],
        },
        'HP and XP': {
            'gui.hud_hp_bars': [[453, 115, 441, 10], [6, 115, 441, 10]],
            'gui.hud_hp_text': [[487, 94, 64, 18], [349, 94, 64, 18]],
            'gui.hud_xp_bar': [[29, 132, 787, 10]],
            'gui.hud_xp_values': [[821, 129, 75, 16]],
        },
        'Name tag': {
            'gui.hud_pokemon_name': [[751, 94, 48, 18], [34, 94, 62, 18]],
            'gui.hud_pokemon_lvl': [[859, 94, 37, 18], [155, 94, 37, 18]],
            'gui.hud_pokemon_gender': [[803, 94, 13, 18], [99, 94, 13, 18]],
            'gui.hud_pokemon_id': [[716, 94, 33, 18], [4, 94, 28, 18]],
            'gui.hud_pokemon_gen': [[819, 94, 37, 18], [115, 94, 38, 18]],
        },
        'Markers': {
            'gui.hud_player_shiny_indicator': [[34, 94, 62, 18]],
            'gui.hud_enemy_shiny_indicator': [[751, 94, 48, 18]],
            'gui.hud_owned_indicator': [[698, 95, 15, 15]],
            'gui.hud_enemy_type': [[738, 68, 51, 18, 'box'], [738, 71, 51, 18, 'minimal']],
            'gui.hud_player_status_badge': [[111, 65, 83, 24, 'box'], [110, 71, 61, 18, 'minimal']],
            'gui.hud_enemy_status_badge': [[661, 65, 70, 24, 'box'], [683, 71, 49, 18, 'minimal']],
        },
    };

    const WARNINGS = {
        'controls.allow_to_choose_moves': 'Half XP',
        'battle.smart_battle': 'Half XP',
        'misc.ssh': 'Restart Anki',
        'controls.key_for_opening_closing_ankimon': 'Restart Anki',
    };

    // HUD switches that do nothing while another one is off: [that one, why].
    const HUD_NEEDS = {
        'gui.hud_xp_bar': ['gui.hud_styling', 'Please enable Styling for bars to show'],
        'gui.hud_hp_bars': ['gui.hud_styling', 'Please enable Styling for bars to show'],
        'gui.battle_log_moves': ['gui.reviewer_text_message_box', 'Please enable Battle Log to show moves'],
        'gui.battle_log_effects': ['gui.reviewer_text_message_box', 'Please enable Battle Log to show effects'],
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

    function node(tag, className, parent) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        parent?.append(element);
        return element;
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
        state.partKey = null;
        const jumps = document.getElementById('group-jumps');
        const select = document.getElementById('section-select');
        const tabs = document.getElementById('section-tabs');
        jumps.replaceChildren();
        select.replaceChildren();
        tabs.replaceChildren();
        const content = document.createDocumentFragment();
        for (const group of groups) {
            const title = group.label;
            const pages = pagesFor(group);
            const jump = button('group-jump px-nav', title, () => openPage(group.label));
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
                    const tab = button('section-tab px-tab', page.label, () => openPage(group.label, page.label));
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
                    if (setting.heading) {
                        node('h4', 'row-heading px-heading', section).textContent = setting.heading;
                        continue;
                    }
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
        updateDependentHudSwitches();
        const group = groups.find(g => g.label === state.activeGroup) || groups[0];
        state.activeGroup = group?.label;
        const pages = group ? pagesFor(group) : [];
        if (!pages.some(p => p.label === state.page)) state.page = pages[0]?.label;
        applySearchFilter();
        updateDirtyUI();
    }

    function buildSettingRow(setting) {
        const row = document.createElement('div');
        row.className = 'setting-row px-row';
        row.dataset.key = setting.key;
        row.classList.toggle('wide', ['chips', 'wishlist', 'keys'].includes(setting.type));
        if (setting.options?.some(o => (o.menu_label || o.label).length > 10)) row.classList.add('long-choice');
        const info = document.createElement('div');
        info.className = 'setting-info';
        const label = button('setting-label px-name', menuLabel(setting), () => selectRow(row));
        label.setAttribute('aria-controls', 'setting-help');
        info.appendChild(label);
        if (WARNINGS[setting.key]) {
            const warning = document.createElement('span');
            warning.className = 'setting-warning px-badge';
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
            SEARCH_WORDS[setting.key],
            state.data.dev_mode ? setting.key : '',
            ...(setting.options || []).map(o => [o.label, o.menu_label, o.description].join(' ')),
            ...(setting.chips || []).flatMap(c => [c.label, MENU_LABELS[c.key], SEARCH_WORDS[c.key]]),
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
                return setting.key === '__chips__hud_element_toggles'
                    ? buildHudPicker(setting) : buildChipGroup(setting);
            case 'keys':
                return buildKeyRow(setting);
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
        input.className = 'setting-input px-field';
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

    // A tile of one wished thing: its picture over its name. `fallback` is the
    // picture for when the first is missing. Without one, a missing picture is
    // hidden and the name stands alone.
    function wishlistTile(className, id, name, src, fallback) {
        const tile = button(className, '', () => {});
        const sprite = node('img', 'wishlist-sprite', tile);
        sprite.alt = '';
        sprite.loading = 'lazy';
        sprite.onerror = () => {
            sprite.onerror = null;
            if (fallback) sprite.src = fallback;
            else sprite.hidden = true;
        };
        if (src) sprite.src = src;
        else sprite.hidden = true;
        node('span', '', tile).textContent = name;
        return tile;
    }

    // What a wishlist holds. Each one draws its entries as tiles, and its
    // picker offers what the player owns until they search for more. An entry
    // is {id, name, image}, with the id in the form the setting saves.
    const WISHLISTS = {
        'battle.auto_catch_wishlist': {
            keyOf: Number,
            entry: ({id, name}) => ({id: Number(id), name}),
            // The sprites of Ankimon's own forms ship with it; same rule as in sprite_functions.py.
            tile: (className, id, name) => wishlistTile(className, id, name,
                `../${id > 20000 ? 'addon_sprites/pokemon' : 'user_files/sprites'}/front_default/${id}.png`,
                '../user_files/sprites/front_default/0.png'),
            title: ({id, name}) => `${name} (#${id})`,
            picker: 'Catch wishlist',
            search: 'Search any Pokémon',
            owned: 'Pokémon you have caught',
            none: 'Search for a Pokémon to add it.',
            noMatch: query => `No Pokémon match “${query}”.`,
            fetchOwned: done => bridge?.getCaughtPokemon?.(done),
            find: (query, done) => bridge?.searchPokemon?.(query, done),
        },
        'gui.item_wishlist': {
            keyOf: String,
            entry: ({id, name, image_url}) => ({id: String(id), name, image: image_url}),
            tile: (className, id, name, image) => wishlistTile(className, id, name, image),
            title: ({name}) => name,
            picker: 'Item wishlist',
            search: 'Search any item',
            owned: 'Every item you can wish for',
            none: 'Search for an item to add it.',
            noMatch: query => `No items match “${query}”.`,
            fetchOwned: done => bridge?.getWishlistItems?.(done),
            find: (query, done) => bridge?.searchWishlistItems?.(query, done),
        },
    };

    // The wishlist is a row of tiles. A click removes one, and Add opens the
    // picker for more.
    function buildWishlistControl(setting) {
        const source = WISHLISTS[setting.key];
        const known = new Map();
        const remember = entry => known.set(String(entry.id), entry);
        (setting.items || []).forEach(entry => remember(source.entry(entry)));
        // The catch wishlist's names arrive as a map from id to name.
        for (const [id, name] of Object.entries(setting.names || {})) remember({id: source.keyOf(id), name});
        const list = node('div', 'wishlist-items');
        const ids = () => (currentValue(setting) || []).map(source.keyOf);

        function toggle(entry) {
            remember(entry);
            const current = ids();
            setEdit(setting.key, current.includes(entry.id) ? current.filter(other => other !== entry.id) : [...current, entry.id]);
            paint();
            updateDirtyUI();
        }

        function paint() {
            list.replaceChildren();
            ids().forEach((id, index) => {
                const entry = known.get(String(id)) || {id, name: '#' + id};
                const tile = source.tile('wishlist-item px-tile', id, entry.name, entry.image);
                tile.title = `Remove ${source.title(entry)}`;
                tile.setAttribute('aria-label', tile.title);
                tile.addEventListener('click', () => {
                    toggle(entry);
                    list.children[index].focus();
                });
                list.append(tile);
            });
            const add = button('wishlist-item wishlist-add px-tile', 'Add', () => {
                openWishlistPicker(source, ids, toggle, () => list.lastElementChild.focus());
            });
            add.setAttribute('aria-label', source === WISHLISTS['gui.item_wishlist']
                ? 'Add an item to the wishlist' : 'Add Pokémon to the wishlist');
            list.append(add);
        }

        paint();
        return list;
    }

    // Shows what the player owns until they search for something else.
    function openWishlistPicker(source, ids, toggle, onClose) {
        const backdrop = node('div', 'wishlist-modal-backdrop', document.body);
        const content = node('div', 'wishlist-modal-content px-box', backdrop);
        content.setAttribute('role', 'dialog');
        content.setAttribute('aria-label', source.picker);
        const header = node('div', 'wishlist-modal-header', content);
        node('h3', 'wishlist-modal-title', header).textContent = source.picker;
        const body = node('div', 'wishlist-modal-body', content);
        const input = node('input', 'setting-input px-field', body);
        input.type = 'text';
        input.placeholder = source.search;
        input.setAttribute('aria-label', input.placeholder);
        const caption = node('p', 'wishlist-modal-subtitle', body);
        const grid = node('div', 'wishlist-suggestions-grid', body);

        let owned = [];
        let request = 0;
        let timer = null;
        let shown = '';  // The search whose results are in the grid.

        function show(entries, text) {
            caption.textContent = text;
            grid.replaceChildren(...entries.map(raw => {
                const entry = source.entry(raw);
                const card = source.tile('wishlist-suggestion-card px-tile', entry.id, entry.name, entry.image);
                card.title = source.title(entry);
                const paint = () => {
                    const listed = ids().includes(entry.id);
                    card.classList.toggle('chosen', listed);
                    card.setAttribute('aria-pressed', String(listed));
                };
                paint();
                card.addEventListener('click', () => {
                    toggle(entry);
                    paint();
                });
                return card;
            }));
        }

        function refresh(pickFirst = false) {
            const query = input.value.trim();
            const current = ++request;  // Ignore answers to an older search.
            if (query.length < 2) {
                shown = '';
                show(owned, owned.length ? source.owned : source.none);
                return;
            }
            source.find(query, result => {
                if (current !== request) return;
                const found = result?.results || [];
                shown = query;
                show(found, found.length ? 'Search results' : source.noMatch(query));
                if (pickFirst) grid.firstElementChild?.click();
            });
        }

        function close() {
            clearTimeout(timer);
            request++;
            backdrop.remove();
            document.removeEventListener('keydown', onKey);
            onClose();
        }
        // Close is above the search field, and the tiles are below it.
        const onKey = event => {
            const target = document.activeElement;
            if (event.key === 'Escape') close();
            else if (target === input) {
                if (!focusOn({ArrowUp: closeButton, ArrowDown: grid.firstElementChild}[event.key])) return;
            } else if (target === closeButton) {
                if (event.key !== 'ArrowDown') return;
                focusOn(input);
            } else if (event.key.startsWith('Arrow') && grid.contains(target)) {
                focusOn(closestTile(target, grid.children, event.key)) || (event.key === 'ArrowUp' && focusOn(input));
            } else return;
            event.preventDefault();
        };

        const closeButton = button('px-button', 'Close', close);
        header.append(closeButton);
        backdrop.addEventListener('click', event => { if (event.target === backdrop) close(); });
        document.addEventListener('keydown', onKey);
        input.addEventListener('input', () => {
            clearTimeout(timer);
            request++;
            timer = setTimeout(refresh, 200);
        });
        input.addEventListener('keydown', event => {
            if (event.key !== 'Enter') return;
            clearTimeout(timer);
            // The grid can still show an older search, so look this one up first.
            if (shown && shown === input.value.trim()) grid.firstElementChild?.click();
            else refresh(true);
        });
        refresh();
        input.focus();
        source.fetchOwned(result => {
            owned = result?.results || [];
            if (input.value.trim().length < 2) refresh();
        });
    }

    function buildChipGroup(setting) {
        const wrap = document.createElement('div');
        wrap.className = 'setting-chips';
        (setting.chips || []).forEach((chip) => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'setting-chip px-switch px-tile';
            btn.dataset.key = chip.key;
            const eventOnly = EVENT_ONLY_CHIP_KEYS.includes(chip.key);
            if (eventOnly) btn.classList.add('event-exclusive');
            const current = (Object.prototype.hasOwnProperty.call(state.edits, chip.key))
                ? state.edits[chip.key] : chip.value;
            if (current && !eventOnly) btn.classList.add('active');
            btn.textContent = chip.label;
            btn.setAttribute('aria-pressed', String(!!current && !eventOnly));
            for (const type of ['pointerenter', 'focus']) {
                btn.addEventListener(type, () => explainPart(chip.key));
            }
            for (const type of ['pointerleave', 'blur']) {
                btn.addEventListener(type, () => explainPart(null));
            }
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
                const [needed, reason] = HUD_NEEDS[chip.key] || [];
                if (needed && !getSettingValue(needed)) {
                    showToast(reason, false, true);
                    return;
                }
                const now = !btn.classList.contains('active');
                if (HUD_TOGGLE_AUTO_SYNC_KEYS.includes(chip.key)) {
                    state.explicitHudOverrides.add(chip.key);
                }
                setEdit(chip.key, now);
                btn.classList.toggle('active', now);
                btn.setAttribute('aria-pressed', String(now));
                updateDependentHudSwitches();
                updateDirtyUI();
            });
            wrap.appendChild(btn);
        });
        return wrap;
    }

    // A picture of the HUD above its switches. Pointing at a switch outlines
    // that element, and turning it off dims it.
    function buildHudPicker(setting) {
        const chips = new Map(Array.from(buildChipGroup(setting).children, chip => [chip.dataset.key, chip]));
        const wrap = node('div', 'hud-picker');
        const picture = node('div', 'hud-picture px-notch', wrap);
        picture.setAttribute('aria-hidden', 'true');
        const switches = node('div', 'setting-chips hud-switches', wrap);
        for (const [label, parts] of Object.entries(HUD_GROUPS)) {
            const group = node('div', 'hud-group', switches);
            node('h4', 'px-heading', group).textContent = label;
            for (const [key, places] of Object.entries(parts)) {
                if (chips.has(key)) group.append(chips.get(key));
                for (const [left, top, width, height, style = ''] of places) {
                    const mark = node('i', style, picture);
                    mark.dataset.part = key;
                    mark.style.cssText = `left:${left / 9}%;top:${top / 1.5}%;width:${width / 9}%;height:${height / 1.5}%`;
                }
            }
        }
        for (const [key, chip] of chips) {
            if (!chip.isConnected && !switches.contains(chip)) switches.firstChild.append(chip);
        }
        picture.append(buildPlainHud());
        return wrap;
    }

    // While Styling is off the reviewer draws plain text with no font of its
    // own, so the picture above the switches becomes a live display of those
    // lines instead of a screenshot: the same battle, both Pokémon, the page's
    // default font, and every switch dimming or highlighting its own words.
    // The sprites are the exception: a switch that is off takes its picture
    // away, so the two sprite toggles make four different pictures. A mark's
    // square hugs its words, so the dashes and pipes around them dim beside
    // them without a square of their own.
    function buildPlainHud() {
        const live = node('div', 'hud-live');
        const words = (parent, key, text) => {
            // The dimming belongs to the words, not to the switch: a pointing
            // square fades nothing of itself.
            const span = node('span', '', parent);
            span.dataset.part = key;
            node('span', '', span).textContent = text;
        };
        const apart = (parent, key, text) => {
            const span = node('span', 'sep', parent);
            span.dataset.sepFor = key;
            span.textContent = text;
        };
        // The paths the reviewer would try for a shiny, one after another,
        // then the plain ones and the substitute, so that a pack without the
        // shiny folders still shows the Pokémon.
        const sprite = (parent, key, files) => {
            const img = node('img', 'live-sprite', parent);
            img.alt = '';
            img.dataset.part = key;
            let attempt = 0;
            img.onerror = () => {
                attempt += 1;
                if (attempt < files.length) img.src = files[attempt];
                else img.style.display = 'none';
            };
            img.src = files[0];
        };
        const nameLine = (parent, id, name, gender, shinyKey, level, statusKey, status, type, captured) => {
            const line = node('div', 'live-line', parent);
            words(line, 'gui.hud_pokemon_id', `[#${id}] `);
            words(line, 'gui.hud_pokemon_name', name);
            words(line, 'gui.hud_pokemon_gender', ` ${gender} `);
            words(line, shinyKey, '⭐ ');
            words(line, 'gui.hud_pokemon_gen', '(Gen 1) ');
            words(line, 'gui.hud_pokemon_lvl', `Lv ${level}`);
            if (type) {
                apart(line, 'gui.hud_enemy_type', ' - ');
                words(line, 'gui.hud_enemy_type', type);
            }
            if (captured) {
                apart(line, 'gui.hud_owned_indicator', ' - ');
                words(line, 'gui.hud_owned_indicator', '[CAPTURED]');
            }
            apart(line, statusKey, ' | ');
            words(line, statusKey, `*${status}`);
        };
        words(live, 'gui.hud_xp_values', 'XP: 2398/3997');
        // The wild Pokémon first, then the player's, as the reviewer stacks them.
        nameLine(live, 133, 'Eevee', '♀', 'gui.hud_enemy_shiny_indicator', 34,
            'gui.hud_enemy_status_badge', 'BURNED', 'Normal', true);
        words(live, 'gui.hud_hp_text', 'HP: 50/91');
        sprite(live, 'gui.hud_enemy_sprite', [
            '../user_files/sprites/front_default/shiny/female/133.png',
            '../user_files/sprites/front_default/shiny/133.png',
            '../user_files/sprites/front_default/female/133.png',
            '../user_files/sprites/front_default/133.png',
            '../user_files/sprites/front_default/0.png',
        ]);
        sprite(live, 'gui.hud_player_sprite', [
            '../user_files/sprites/back_default/shiny/25.png',
            '../user_files/sprites/back_default/25.png',
            '../user_files/sprites/front_default/shiny/25.png',
            '../user_files/sprites/front_default/25.png',
            '../user_files/sprites/front_default/0.png',
        ]);
        nameLine(live, 25, 'Pikachu', '♂', 'gui.hud_player_shiny_indicator', 36,
            'gui.hud_player_status_badge', 'POISONED', '', false);
        words(live, 'gui.hud_hp_text', 'HP: 65/82');
        return live;
    }

    function explainPart(key) {
        state.partKey = key;
        for (const mark of document.querySelectorAll('.hud-picture i, .hud-live [data-part]')) {
            mark.classList.toggle('hot', mark.dataset.part === key);
        }
        updateHelp();
    }

    function paintHudPicture() {
        const picture = document.querySelector('.hud-picture');
        if (!picture) return;
        picture.classList.toggle('plain', !getSettingValue('gui.hud_styling'));
        picture.classList.toggle('minimal', getSettingValue('gui.hud_status_style') === 'minimal');
        for (const mark of picture.querySelectorAll(':scope > i')) {
            const off = !getSettingValue(mark.dataset.part);
            // A shiny Pokémon's name loses its gold, not its place.
            const gold = mark.dataset.part.endsWith('shiny_indicator');
            mark.classList.toggle('off', off && !gold);
            mark.style.backdropFilter = off && gold ? 'grayscale(1) contrast(1.06) brightness(1.14)' : '';
        }
        // The plain text dims its own words where the reviewer would drop
        // them, and a sprite switch takes its whole picture away.
        for (const part of picture.querySelectorAll('.hud-live [data-part]')) {
            const off = !getSettingValue(part.dataset.part);
            if (part.classList.contains('live-sprite')) part.classList.toggle('gone', off);
            else part.classList.toggle('off', off);
        }
        // The dashes and pipes dim with the words they lead into.
        for (const sep of picture.querySelectorAll('.hud-live [data-sep-for]')) {
            sep.classList.toggle('off', !getSettingValue(sep.dataset.sepFor));
        }
    }

    const KEY_ROW = '`1234567890-=';
    const KEY_ACTIONS = {
        'controls.defeat_key': 'Flee',
        'controls.catch_key': 'Items',
        'controls.defeat_only_key': 'Defeat',
        'controls.catch_only_key': 'Catch',
        'controls.team_cycle_key': 'Next',
    };
    // What a key does now: [label on the key, description].
    const TAKEN_KEYS = {
        1: ['Again', 'grades cards Again'],
        2: ['Hard', 'grades cards Hard'],
        3: ['Good', 'grades cards Good'],
        4: ['Easy', 'grades cards Easy'],
        8: ['HUD', 'shows or hides the HUD'],
        '-': ['Bury', 'buries the card until tomorrow'],
        '=': ['Bury', 'buries the whole note until tomorrow'],
    };
    // Anki's audio keys. An action replaces the one it lands on.
    const AUDIO_KEYS = {
        5: ['Pause', 'pauses card audio in Anki'],
        6: ['−5 sec', 'goes back 5 seconds in card audio'],
        7: ['+5 sec', 'skips ahead 5 seconds in card audio'],
    };

    // The shortcut a key press stands for, or null if Anki can't use it.
    // Qt calls Command "Ctrl" and Control "Meta" on a Mac.
    function shortcutFrom(event) {
        const mac = navigator.platform.startsWith('Mac');
        // Option types symbols on a Mac, so read the physical key instead.
        const key = (event.altKey && /^(?:Key|Digit)(.)$/.exec(event.code)?.[1]) || event.key;
        if (key.length > 1 && !/^F\d+$/.test(key)) return null;
        const letter = key.toLowerCase() !== key.toUpperCase();
        const parts = [
            event.ctrlKey && (mac ? 'Meta' : 'Ctrl'),
            event.metaKey && (mac ? 'Ctrl' : 'Meta'),
            event.altKey && 'Alt',
            event.shiftKey && letter && 'Shift',  // "!" already means Shift+1.
        ].filter(Boolean);
        return parts.length ? [...parts, key.toUpperCase()].join('+') : key;
    }

    // A number row with the battle actions on their keys. Drag an action to
    // another key or off the keyboard, or click it and press one. Used keys swap. Actions without a
    // key wait below the row.
    function buildKeyRow(setting) {
        const wrap = node('div', 'key-row');
        const board = node('div', 'keyboard', wrap);
        const other = node('div', 'key-other', wrap);  // Actions on any other key
        const caps = {};
        let armed = null;  // Action waiting for a key press
        let held = null;   // Key whose message stays until the mouse leaves it

        const keyOf = action => String(currentValue(action) ?? '');
        const holder = name => setting.chips.find(action => keyOf(action).toLowerCase() === name.toLowerCase());
        const dragging = () => board.classList.contains('dragging');

        // Messages use the dialogue box, with the action's icon.
        function tell(main, detail, action) {
            document.getElementById('help-text').textContent = main;
            document.getElementById('help-detail').textContent = detail;
            if (action) setIcon(document.querySelector('#setting-help img'), ICONS[action.key]);
        }

        function rest() {
            if (!held && !armed) explainPart(null);
        }

        // An action that moves takes the mouse's "leave" to its new key, although the
        // mouse was never there. That must not wipe the message about the move.
        function letGoOnLeave(key) {
            let entered = false;
            key.addEventListener('pointerenter', () => { entered = true; });
            key.addEventListener('pointerleave', () => {
                if (entered && key === held && !armed) held = null;
                entered = false;
                rest();
            });
        }

        for (const name of KEY_ROW) {
            const cap = node('div', 'keycap px-key', board);
            cap.dataset.cap = name;
            cap.classList.toggle('taken', name in TAKEN_KEYS);
            node('b', '', cap).textContent = name;
            const [label, use] = TAKEN_KEYS[name] || AUDIO_KEYS[name] || ['', ''];
            node('small', '', cap).textContent = label;
            cap.addEventListener('pointerenter', () => {
                if (cap === held || armed || dragging() || holder(name)) return;
                held = null;
                // Wait for the row to show its own description first.
                requestAnimationFrame(() => {
                    if (held || armed || !cap.matches(':hover')) return;
                    if (!use) tell(`${name} is free.`, 'Drop an action here.');
                    else tell(`${name} ${use}.`, name in TAKEN_KEYS ? 'Not available for battle actions.' : 'An action here replaces it.');
                });
            });
            letGoOnLeave(cap);
            caps[name] = cap;
        }

        const tokens = setting.chips.map(action => {
            const token = button('key-token', '', () => {});
            token.dataset.key = action.key;
            token.setAttribute('aria-label', menuLabel(action));
            const icon = node('img', 'icon-item-sprite', token);
            icon.alt = '';
            icon.draggable = false;
            setIcon(icon, ICONS[action.key]);
            node('span', '', token).textContent = KEY_ACTIONS[action.key];
            const explain = () => {
                if (!armed && !dragging() && (!held || token.parentElement !== held)) explainPart(action.key);
            };
            token.addEventListener('pointerenter', explain);
            token.addEventListener('focus', explain);
            token.addEventListener('pointerleave', rest);
            token.addEventListener('blur', () => {
                if (armed === action) disarm();
                rest();
            });
            token.addEventListener('pointerdown', event => startDrag(event, action, token));
            token.addEventListener('keydown', event => {
                const step = {ArrowLeft: -1, ArrowRight: 1}[event.key];
                if (event.key === 'Enter' || event.key === ' ') arm(action, token);
                else if (event.key === 'Backspace' || event.key === 'Delete') unbind(action);
                else if (step) {
                    const free = Array.from(KEY_ROW).filter(name => !(name in TAKEN_KEYS) && (!holder(name) || holder(name) === action));
                    const next = free[free.indexOf(keyOf(action)) + step];
                    if (next) assign(action, next);
                } else return;
                event.preventDefault();
                event.stopPropagation();
                token.focus();
            });
            return [action, token];
        });

        function paint() {
            other.replaceChildren();
            for (const [action, token] of tokens) {
                const cap = caps[keyOf(action)];
                if (cap && holder(keyOf(action)) === action) cap.append(token);
                else {
                    const custom = node('div', 'px-key', other);
                    custom.classList.toggle('used', !!keyOf(action));
                    custom.classList.toggle('wide', keyOf(action).length > 3);
                    // Players see that it's not on a key. Screen readers need the words.
                    node('b', keyOf(action) ? '' : 'sr-only', custom).textContent = keyOf(action) || 'No key';
                    custom.append(token);
                    letGoOnLeave(custom);
                }
            }
            for (const cap of Object.values(caps)) cap.classList.toggle('used', !!cap.querySelector('.key-token'));
        }

        function assign(action, name) {
            const from = keyOf(action);
            const cap = caps[name];
            if (name in TAKEN_KEYS) {
                held = cap;
                cap.classList.remove('refused');
                void cap.offsetWidth;  // Restart the shake.
                cap.classList.add('refused');
                setTimeout(() => cap.classList.remove('refused'), 900);
                tell(`${name} ${TAKEN_KEYS[name][1]}, so it can't be used.`,
                    from ? `${menuLabel(action)} stays on ${from}.` : `${menuLabel(action)} still has no key.`, action);
                return;
            }
            const swapped = holder(name) === action ? null : holder(name);
            setEdit(action.key, name);
            if (swapped) setEdit(swapped.key, from);
            paint();
            updateDirtyUI();
            held = cap || other;
            tell(`${menuLabel(action)} is on ${name}.`,
                swapped ? `${menuLabel(swapped)} ${from ? `moved to ${from}` : 'has no key now'}.`
                    : cap && !AUDIO_KEYS[name] ? 'Save to keep it.' : 'It replaces the Anki shortcut on that key, if any.',
                action);
        }

        function unbind(action) {
            if (!keyOf(action)) return;
            setEdit(action.key, '');
            paint();
            updateDirtyUI();
            held = other.querySelector(`[data-key="${action.key}"]`).parentElement;
            tell(`${menuLabel(action)} has no key now.`, 'Save to keep it that way.', action);
        }

        function arm(action, token) {
            disarm();
            token.focus();
            armed = action;
            held = token.parentElement;
            token.classList.add('armed');
            tell(`Press a key for ${menuLabel(action)}.`,
                keyOf(action) ? 'Esc cancels. Backspace removes its key.' : 'Esc cancels.', action);
        }

        function disarm() {
            armed = null;
            wrap.querySelector('.armed')?.classList.remove('armed');
        }

        function startDrag(event, action, token) {
            if (event.button) return;
            const {top} = token.getBoundingClientRect();
            const width = Math.min(token.offsetWidth, board.firstChild.offsetWidth);  // At most one key
            const left = event.clientX - width / 2;
            let ghost = null;
            let over = null;
            let off = false;  // Off the keyboard, where letting go removes the key
            const move = e => {
                const [x, y] = [e.clientX - event.clientX, e.clientY - event.clientY];
                if (!ghost) {
                    if (Math.hypot(x, y) < 5) return;
                    disarm();
                    ghost = token.cloneNode(true);
                    ghost.classList.add('ghost', 'px-key', 'used');
                    ghost.style.width = width + 'px';
                    document.body.append(ghost);
                    token.classList.add('lifted');
                    board.classList.add('dragging');
                }
                ghost.style.transform = `translate(${left + x}px, ${top + y}px)`;
                over?.classList.remove('over');
                const under = document.elementsFromPoint(e.clientX, e.clientY);
                over = under.find(el => el.matches('.keycap'));
                over?.classList.add('over');
                // An action on a letter starts below the keyboard. Its own box is no way out.
                const out = !!keyOf(action) && !under.includes(board) && !under.includes(token.parentElement);
                if (out === off) return;
                off = out;
                ghost.classList.toggle('used', !off);  // Gray, as it will look below the row
                if (off) tell(`Let go to take ${menuLabel(action)} off ${keyOf(action)}.`, 'It will have no key.', action);
                else explainPart(action.key);
            };
            const end = e => {
                for (const type of ['pointermove', 'pointerup', 'pointercancel']) window.removeEventListener(type, type === 'pointermove' ? move : end);
                over?.classList.remove('over');
                token.classList.remove('lifted');
                board.classList.remove('dragging');
                ghost?.remove();
                if (e.type !== 'pointerup') {
                    if (off) explainPart(action.key);
                    return;
                }
                if (!ghost) arm(action, token);
                else if (over && over.dataset.cap !== keyOf(action)) assign(action, over.dataset.cap);
                else if (off) unbind(action);
            };
            for (const type of ['pointermove', 'pointerup', 'pointercancel']) window.addEventListener(type, type === 'pointermove' ? move : end);
        }

        // Key presses light up the row, and set the action that was clicked.
        const onKey = event => {
            if (!wrap.isConnected) {
                window.removeEventListener('keydown', onKey, true);
                return;
            }
            const cap = caps[event.key];
            cap?.classList.add('pressed');
            setTimeout(() => cap?.classList.remove('pressed'), 160);
            if (!armed || ['Shift', 'Control', 'Alt', 'Meta', 'Enter', ' ', 'Tab'].includes(event.key)) return;
            event.preventDefault();
            event.stopImmediatePropagation();
            const action = armed;
            const name = shortcutFrom(event);
            const remove = event.key === 'Backspace' || event.key === 'Delete';
            if (event.key !== 'Escape' && !remove && !name) {
                tell("Anki can't use that key.", 'Try a letter, a number or an F key.', action);
                return;
            }
            disarm();
            held = null;
            if (event.key === 'Escape') explainPart(action.key);
            else if (remove) unbind(action);
            else assign(action, name);
        };
        window.addEventListener('keydown', onKey, true);
        paint();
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
        wrap.className = 'setting-stepper px-stepper';
        for (const direction of [-1, 1]) {
            const action = direction < 0 ? 'Previous' : 'Next';
            const arrow = button(`step-${action.toLowerCase()} px-arrow ${action.toLowerCase()}`, '', () => step(direction));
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
        const toggle = button('setting-toggle px-switch', '', () => {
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
        toggle.appendChild(document.createElement('span'));
        paintToggle(toggle, currentValue(setting));
        return toggle;
    }

    function paintToggle(toggle, value) {
        toggle.setAttribute('aria-checked', String(value));
        toggle.firstElementChild.textContent = value ? 'On' : 'Off';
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

    // The keys Show Sprites syncs right now: the markers only while Styling
    // turns them into pictures, the sprites and bars the rest of the time.
    function hudSyncKeys() {
        return getSettingValue('gui.hud_styling')
            ? HUD_MARKER_SYNC_KEYS
            : HUD_SPRITE_SYNC_KEYS;
    }

    function syncHudTogglesForSpriteVisibility() {
        const mainKey = 'gui.show_sprites_across_ankimon';
        const mainValue = getSettingValue(mainKey);
        if (mainValue === undefined) return;

        hudSyncKeys().forEach((key) => {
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
        if (options.length > 4) {
            select.classList.add('px-field');
            return select;
        }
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
        slider.className = 'px-slider';
        slider.min = 0;
        slider.max = 100;
        slider.value = Math.round(currentValue(setting) * 100);
        const output = document.createElement('output');
        const paint = () => {
            output.textContent = slider.value + '%';
            slider.style.setProperty('--level', output.textContent);
        };
        paint();
        slider.addEventListener('input', () => {
            paint();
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
        input.className = 'setting-input px-field numeric';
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
        input.className = 'setting-input px-field';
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

    function updateDependentHudSwitches() {
        for (const [key, [needed, reason]] of Object.entries(HUD_NEEDS)) {
            const toggle = document.querySelector(`.setting-chip[data-key="${key}"]`);
            if (!toggle) continue;
            const available = !!getSettingValue(needed);
            toggle.classList.toggle('unavailable', !available);
            toggle.setAttribute('aria-disabled', String(!available));
            toggle.title = available ? '' : reason;
        }

        const stylingEnabled = !!getSettingValue('gui.hud_styling');
        const statusStyle = state.rows.get('gui.hud_status_style');
        statusStyle?.classList.toggle('unavailable', !stylingEnabled);
        for (const control of statusStyle?.querySelectorAll('.setting-stepper > *') || []) {
            control.disabled = !stylingEnabled;
        }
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
        paintHudPicture();
    }

    function selectRow(row) {
        const previous = state.rows.get(state.activeKey);
        if (previous !== row) previous?.classList.remove('current');
        state.activeKey = row?.dataset.key ?? null;
        row?.classList.add('current');
        updateHelp();
    }

    // Explain the switch being pointed at, then the row with the cursor.
    function updateHelp() {
        const help = document.getElementById('setting-help');
        const key = state.partKey ?? state.activeKey;
        const setting = state.settings.get(key);
        let description = 'Point at a setting to see what it does.';
        let {group, page} = {group: state.activeGroup, page: state.page};
        if (setting) {
            const value = currentValue(setting);
            const option = setting.options?.find(o => String(o.value) === String(value));
            description = option?.description || setting.description || menuLabel(setting);
            ({group, page} = state.rows.get(state.activeKey)?.closest('.settings-group').dataset ?? {group, page});
        }
        const [main, detail = ''] = description.split('\n');
        document.getElementById('help-text').textContent = main;
        document.getElementById('help-detail').textContent = detail;
        help.classList.remove('hidden');
        setIcon(help.querySelector('img'), ICONS[key] || ICONS[page] || ICONS[group] || 'x-speed');
    }

    function openPage(group, page) {
        const target = state.data.groups.find(g => g.label === group);
        if (!target) return;
        state.activeGroup = group;
        state.page = page ?? pagesFor(target)[0].label;
        setSearch('');
    }

    // Another screen can send the player to one setting, such as the active region.
    function showSetting(key) {
        const row = state.rows.get(key);
        if (!row) return;
        const {group, page} = row.closest('.settings-group').dataset;
        openPage(group, page);
        selectRow(row);
        focusRow();
    }

    function normalize(text) {
        return text.toLowerCase().normalize('NFD').replace(/['’\u0300-\u036f]/g, '')
            .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
    }

    // "sounds" and "sound" are the same search. Two letters must start a word,
    // or "hp" and "id" would match in the middle of unrelated ones.
    function hasWord(terms, word) {
        if (word.length < 3) return (' ' + terms).includes(' ' + word);
        const stem = word.replace(/(ing|ed|es|s)$/, '');
        return terms.includes(stem.length > 3 ? stem : word);
    }

    // One slip, or two in a long word. Swapped letters count as one slip.
    function isTypo(word, term) {
        const limit = word.length > 7 ? 2 : 1;
        if (word.length < 4 || word[0] !== term[0] || Math.abs(word.length - term.length) > limit) return false;
        const cost = Array.from({length: word.length + 1}, (_, i) => [i]);
        for (let j = 1; j <= term.length; j++) cost[0][j] = j;
        for (let i = 1; i <= word.length; i++) {
            for (let j = 1; j <= term.length; j++) {
                const same = word[i - 1] === term[j - 1];
                cost[i][j] = Math.min(cost[i - 1][j] + 1, cost[i][j - 1] + 1, cost[i - 1][j - 1] + !same);
                if (i > 1 && j > 1 && word[i - 1] === term[j - 2] && word[i - 2] === term[j - 1]) {
                    cost[i][j] = Math.min(cost[i][j], cost[i - 2][j - 2] + 1);
                }
            }
        }
        return cost[word.length][term.length] <= limit;
    }

    // Returns the keys that answer a search. Settings with every word win. If
    // there are none, keep the ones that match the most telling words.
    function findSettings(text) {
        const all = text.split(' ');
        const useful = all.filter(word => !FILLER.has(word));
        const terms = Array.from(state.rows, ([key, row]) => {
            const {group, page} = row.closest('.settings-group').dataset;
            return [key, normalize([row.dataset.search, row.dataset.alias, group, page].join(' '))];
        });
        const matches = (useful.length ? useful : all).map(word => {
            const exact = terms.filter(([, text]) => hasWord(text, word));
            const found = exact.length ? exact
                : terms.filter(([, text]) => text.split(' ').some(term => isTypo(word, term)));
            return new Set(found.map(([key]) => key));
        });
        const keys = terms.map(([key]) => key);
        const complete = keys.filter(key => matches.every(match => match.has(key)));
        if (complete.length) return new Set(complete);
        // A word that few settings share says more than a common one.
        const score = key => matches.reduce((sum, match) => sum + (match.has(key) ? 1 / match.size : 0), 0);
        const best = Math.max(...keys.map(score));
        return new Set(best > 0 ? keys.filter(key => score(key) >= best * 0.6) : []);
    }

    function setSearch(text) {
        const input = document.getElementById('settings-search');
        if (input.value !== text) input.value = text;
        state.search = normalize(text);
        document.getElementById('clear-search').classList.toggle('hidden', !text);
        applySearchFilter(true);
        document.querySelector('.content-scroll').scrollTop = 0;
    }

    function applySearchFilter(resetSelection = false) {
        const search = state.search;
        const group = state.activeGroup;
        document.getElementById('settings-content').classList.toggle('searching', !!search);
        document.getElementById('section-title').textContent = search ? 'Search results' : group;
        document.getElementById('section-select').value = group;
        document.querySelectorAll('.group-jump').forEach(btn => {
            btn.setAttribute('aria-current', String(!search && btn.dataset.group === group));
        });
        document.querySelectorAll('.section-tab').forEach(tab => {
            tab.classList.toggle('hidden', !!search || tab.dataset.group !== group);
            tab.setAttribute('aria-current', String(tab.dataset.page === state.page));
        });

        const hits = search ? findSettings(search) : new Set();
        if (!search) {
            for (const [key, row] of state.rows) {
                const {group: name, page} = row.closest('.settings-group').dataset;
                if (name === group && page === state.page) hits.add(key);
            }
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
        // A new page has no cursor until the player picks a row.
        if (resetSelection) state.partKey = null;
        selectRow(!resetSelection && hits.has(state.activeKey) ? state.rows.get(state.activeKey) : null);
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

        const opener = document.activeElement;
        const backdrop = node('div', 'wishlist-modal-backdrop', document.body);
        const content = node('div', 'wishlist-modal-content unsaved px-box', backdrop);
        content.setAttribute('role', 'dialog');
        content.setAttribute('aria-label', 'Unsaved changes');
        node('h3', 'wishlist-modal-title', content).textContent = 'Unsaved changes';
        node('p', '', content).textContent =
            `You have ${n} unsaved ${n === 1 ? 'change' : 'changes'}. Save before leaving?`;

        const close = () => {
            backdrop.remove();
            unsavedGuardOpen = false;
            document.removeEventListener('keydown', handleEsc);
            opener.focus();
        };
        const handleEsc = (e) => { if (e.key === 'Escape') close(); };

        const stay = button('px-button', 'Stay', close);
        const discard = button('px-button', 'Discard', () => {
            state.edits = {};
            state.explicitHudOverrides.clear();
            state.explicitGifOverrides.clear();
            renderAll();
            close();
            proceed();
        });
        const save = button('px-button primary', 'Save', () => {
            close();
            onSave(proceed);
        });
        node('div', 'unsaved-actions', content).append(stay, discard, save);
        // Clicking the dim backdrop keeps the user on the page (safe default).
        backdrop.addEventListener('click', (e) => { if (e.target === backdrop) close(); });
        document.addEventListener('keydown', handleEsc);
        stay.focus();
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

    // Sections opened with the arrow keys. Seeing them all earns a hidden badge.
    const toured = new Set();

    // Tiles that a row's arrow keys step into.
    const TILE = '.setting-chip, .wishlist-item, .key-token';

    function focusOn(element) {
        if (!element?.getClientRects().length) return false;
        element.focus({preventScroll: true});
        element.scrollIntoView({block: 'nearest', inline: 'nearest'});
        return true;
    }

    function focusSection() {
        const jumps = Array.from(document.querySelectorAll('.group-jump'));
        return focusOn(jumps.find(jump => jump.dataset.group === state.activeGroup));
    }

    function focusTab() {
        return focusOn(document.querySelector('.section-tab[aria-current="true"]:not(.hidden)'));
    }

    function focusRow() {
        const row = state.rows.get(state.activeKey) || document.querySelector('.setting-row:not(.hidden)');
        return focusOn(row?.querySelector('.setting-label'));
    }

    function moveSection(offset) {
        const groups = state.data.groups.map(group => group.label);
        const index = groups.indexOf(state.activeGroup) + offset;
        const next = groups[(index + groups.length) % groups.length];
        toured.add(state.activeGroup).add(next);
        openPage(next);
        focusSection();
        if (toured.size < groups.length || !bridge?.earnTourBadge) return;
        toured.clear();
        bridge.earnTourBadge(isNew => {
            if (isNew) showToast('You found a secret badge! See it in your Profile.');
        });
    }

    // The closest tile in the direction of an arrow key, whatever the grid.
    function closestTile(target, tiles, key) {
        const vertical = key === 'ArrowUp' || key === 'ArrowDown';
        const offset = key === 'ArrowUp' || key === 'ArrowLeft' ? -1 : 1;
        const [along, across] = vertical ? ['top', 'left'] : ['left', 'top'];
        const from = target.getBoundingClientRect();
        const steps = Array.from(tiles, tile => {
            const box = tile.getBoundingClientRect();
            return {tile, ahead: (box[along] - from[along]) * offset, aside: Math.abs(box[across] - from[across])};
        }).filter(step => step.ahead > 5 && (!vertical || step.aside < 5));
        steps.sort((a, b) => a.ahead - b.ahead || a.aside - b.aside);
        return steps[0]?.tile;
    }

    // Sections are on the left, tabs are above and settings are below, so the
    // arrow keys move between them like a D-pad. Returns true if the key did so.
    function onSectionKey(key, target) {
        const offset = {ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1}[key];
        if (!offset) return false;
        const vertical = key === 'ArrowUp' || key === 'ArrowDown';
        if (target.matches('.group-jump')) {
            if (vertical) moveSection(offset);
            else if (key === 'ArrowRight') return focusTab() || focusRow();
            return true;
        }
        if (target.matches('.section-tab')) {
            if (vertical) return key === 'ArrowDown' && focusRow();
            const tabs = Array.from(document.querySelectorAll('.section-tab:not(.hidden)'));
            const next = tabs[tabs.indexOf(target) + offset];
            next?.click();
            return next ? focusOn(next) : key === 'ArrowLeft' && focusSection();
        }
        if (target.matches('.key-token')) return key === 'ArrowUp' && focusRow();
        const grid = target.matches('.setting-chip, .wishlist-item') && target.closest('.setting-chips, .wishlist-items');
        if (grid) {
            return focusOn(closestTile(target, grid.querySelectorAll('.setting-chip, .wishlist-item'), key)) || (offset < 0 && focusRow());
        }
        return false;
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
        if (onSectionKey(event.key, target)) {
            event.preventDefault();
            return;
        }
        if (target.matches('select') && !target.closest('.setting-stepper')) return;
        const focused = target.closest('.setting-row');
        const row = state.rows.get(state.activeKey);
        if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
            if (!focused && target !== document.body && target !== search) return;
            const rows = Array.from(document.querySelectorAll('.setting-row:not(.hidden)'));
            if (!rows.length) return;
            event.preventDefault();
            const offset = event.key === 'ArrowUp' ? -1 : 1;
            if (offset < 0 && (!row || row === rows[0]) && focusTab()) return;
            if (offset > 0 && target.matches('.setting-label') && focusOn(focused.querySelector(TILE))) return;
            const index = target === search || !row ? 0 : (rows.indexOf(row) + offset + rows.length) % rows.length;
            const next = rows[index];
            selectRow(next);
            next.querySelector('.setting-label').focus({preventScroll: true});
            next.scrollIntoView({block: 'nearest'});
        } else if (row && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
            if ((!focused && target !== document.body) || target.closest('.setting-chips, .wishlist-items')) return;
            const right = event.key === 'ArrowRight';
            const toggle = row.querySelector('.setting-toggle');
            const control = toggle || row.querySelector(right ? '.step-next' : '.step-previous');
            if (control) {
                event.preventDefault();
                if (focused !== row) row.querySelector('.setting-label').focus();
                // A switch moves with the key: left is off, right is on.
                if (!toggle || right !== !!getSettingValue(row.dataset.key)) control.click();
            } else if (right ? focusOn(row.querySelector(TILE)) : focusSection()) {
                // Step into a group of switches, or out to the sections.
                event.preventDefault();
            }
        } else if ((event.key === 'Enter' || event.key === ' ') && target.matches('.setting-label')) {
            // Flip a switch or take the next choice. Otherwise start editing.
            event.preventDefault();
            const change = focused.querySelector('.setting-toggle, .step-next');
            if (change) change.click();
            else focused.querySelector('select, input, ' + TILE)?.focus();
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

        // The cursor belongs to the list. It leaves with the keyboard.
        for (const id of ['group-jumps', 'section-tabs']) {
            document.getElementById(id).addEventListener('focusin', () => selectRow(null));
        }
        const list = document.getElementById('settings-content');
        const select = e => {
            const row = e.target.closest('.setting-row');
            if (row && row.dataset.key !== state.activeKey) selectRow(row);
        };
        list.addEventListener('focusin', select);
        list.addEventListener('pointerdown', select);
        list.addEventListener('pointermove', e => {
            if (e.pointerType === 'mouse' && !e.buttons) select(e);
        });
        // A click anywhere on a row works its control: flip the switch, take the
        // next choice, or go to the field.
        list.addEventListener('click', e => {
            const row = e.target.closest('.setting-row:not(.wide)');
            if (!row || e.target.closest('.setting-control :is(button, input, select)')) return;
            const change = row.querySelector('.setting-toggle, .step-next');
            if (change) {
                change.click();
                return;
            }
            const field = row.querySelector('input, select');
            field?.focus();
            if (field?.matches('.setting-input')) field.setSelectionRange(field.value.length, field.value.length);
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
