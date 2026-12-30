// Ankimon Friends screen — Pokémon-PC native Pixel-UI wired to ankimon-friends-backend.
// Strict DOM-API construction only (zero HTML injection sinks).

(function () {
    'use strict';

    const SVG_NS = 'http://www.w3.org/2000/svg';
    const ITEM_SPRITES = '../user_files/sprites/items/';
    const BUNDLED_ITEM_SPRITES = '../addon_sprites/items/';
    const TRAINER_SPRITES = '../addon_sprites/trainers/';
    const POKEMON_GIF_ROOT = '../user_files/sprites/front_default_gif/';
    const POKEMON_PNG_ROOT = '../user_files/sprites/front_default/';
    const FALLBACK_TRAINER = 'steven-gen3';

    const TIER_BALL_SLUG = {
        good: 'poke-ball',
        great: 'great-ball',
        ultra: 'ultra-ball',
        hyper: 'master-ball',
    };
    const TIER_LABEL = {
        good: 'Good',
        great: 'Great',
        ultra: 'Ultra',
        hyper: 'Hyper',
    };

    let friendsBridge = null;
    let navBridge = null;
    let payload = null;
    let busy = false;
    let toastTimer = null;
    let unwrapTimer = null;

    const ui = {
        tierFilter: 'all',
        sortBy: 'priority',
        selectedId: null,
        drawerOpen: false,
        unwrapPhase: 'idle', // 'idle' | 'spinning' | 'revealed'
        unwrapStartedAt: 0,
        lastRewards: [],
        lastClaimedSenders: [],
        recentSendersToday: {}, // user_id -> { display_name, trainer_sprite }
        activeModal: null, // null | 'add_friend' | 'connection' | 'unfriend'
    };

    // ------------------------------------------------------------------
    // Safe DOM & SVG helpers (strict DOM-node creation only)
    // ------------------------------------------------------------------
    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
    }

    function clear(node) {
        while (node.firstChild) node.removeChild(node.firstChild);
    }

    function svgEl(tag, attrs) {
        const node = document.createElementNS(SVG_NS, tag);
        if (attrs) {
            Object.keys(attrs).forEach((k) => node.setAttribute(k, String(attrs[k])));
        }
        return node;
    }

    function itemImg(slug, alt, className) {
        const clean = String(slug || '').toLowerCase().replace(/[^a-z0-9-]/g, '') || 'poke-ball';
        const img = document.createElement('img');
        img.src = ITEM_SPRITES + clean + '.png';
        img.alt = alt || '';
        if (className) img.className = className;
        img.addEventListener('error', () => {
            if (!img.dataset.stage) {
                img.dataset.stage = 'bundled';
                img.src = BUNDLED_ITEM_SPRITES + clean + '.png';
            } else {
                img.style.display = 'none';
            }
        });
        return img;
    }

    function trainerImg(spriteName, alt, className) {
        const safe = (spriteName || '').replace(/\.png$/i, '').replace(/[^A-Za-z0-9_-]/g, '');
        const img = document.createElement('img');
        img.src = TRAINER_SPRITES + (safe || FALLBACK_TRAINER) + '.png';
        img.alt = alt || '';
        if (className) img.className = className;
        img.addEventListener('error', () => {
            if (!img.dataset.fallback) {
                img.dataset.fallback = '1';
                img.src = TRAINER_SPRITES + FALLBACK_TRAINER + '.png';
            }
        });
        return img;
    }

    function buddyImg(buddy, className) {
        if (!buddy || !buddy.species_id) return null;
        const id = Number(buddy.species_id);
        if (!Number.isFinite(id) || id <= 0) return null;
        const shinyPath = buddy.shiny ? 'shiny/' : '';
        const img = document.createElement('img');
        img.src = POKEMON_GIF_ROOT + shinyPath + id + '.gif';
        img.alt = buddy.name || '';
        if (className) img.className = className;
        img.addEventListener('error', () => {
            if (img.dataset.stage === 'png') {
                img.style.display = 'none';
                return;
            }
            img.dataset.stage = 'png';
            img.src = POKEMON_PNG_ROOT + shinyPath + id + '.png';
        });
        return img;
    }

    function buildFlameSvg(off) {
        const c1 = off ? '#59687a' : '#df6969';
        const c2 = off ? '#0d1117' : '#f4a482';
        const svg = svgEl('svg', { viewBox: '0 0 12 14', 'shape-rendering': 'crispEdges', 'aria-hidden': 'true' });
        const rects = [
            [5, 1, 2, 2, c1], [4, 3, 4, 2, c1], [2, 5, 8, 5, c1],
            [3, 10, 6, 2, c1], [5, 6, 2, 4, c2],
        ];
        rects.forEach(([x, y, w, h, fill]) => svg.appendChild(svgEl('rect', { x, y, width: w, height: h, fill })));
        return svg;
    }

    function buildGiftSvg() {
        const svg = svgEl('svg', { viewBox: '0 0 16 16', 'shape-rendering': 'crispEdges', 'aria-hidden': 'true' });
        const rects = [
            [4, 1, 3, 3, '#ec2d7a'], [9, 1, 3, 3, '#ec2d7a'], [7, 2, 2, 3, '#ff5c9e'],
            [6, 5, 4, 2, '#f7e231'], [4, 7, 8, 2, '#f7e231'], [3, 9, 10, 2, '#ffffff'],
            [2, 11, 12, 2, '#f7e231'], [1, 13, 14, 2, '#d8276e'],
        ];
        rects.forEach(([x, y, w, h, fill]) => svg.appendChild(svgEl('rect', { x, y, width: w, height: h, fill })));
        return svg;
    }

    function buildCampfireDoneSvg() {
        const svg = svgEl('svg', { viewBox: '0 0 18 18', 'shape-rendering': 'crispEdges', 'aria-hidden': 'true' });
        const e1 = svgEl('rect', { x: 5, y: 2, width: 1, height: 1, fill: '#77baff', class: 'fr-ember-a' });
        const e2 = svgEl('rect', { x: 12, y: 3, width: 1, height: 1, fill: '#ffce63', class: 'fr-ember-b' });
        svg.appendChild(e1);
        svg.appendChild(e2);
        const rects = [
            [8, 3, 2, 2, '#ff9600'], [7, 5, 4, 2, '#ff9600'], [6, 7, 6, 4, '#ffce63'],
            [7, 8, 4, 3, '#ffe699'], [8, 9, 2, 2, '#ffffff'], [4, 12, 10, 2, '#8b5a3c'],
            [3, 13, 3, 2, '#6b4228'], [12, 13, 3, 2, '#6b4228'], [5, 14, 8, 2, '#52321e'],
        ];
        rects.forEach(([x, y, w, h, fill]) => svg.appendChild(svgEl('rect', { x, y, width: w, height: h, fill })));
        return svg;
    }

    function buildDuo(spriteName, buddy, small) {
        const stage = el('span', 'fr-duo-stage fr-sprite-el');
        const unit = el('span', 'fr-duo-unit');
        unit.appendChild(trainerImg(spriteName, '', small ? 'fr-trainer-img sm' : 'fr-trainer-img'));
        const bImg = buddyImg(buddy, 'fr-buddy-img');
        if (bImg) {
            const box = el('span', small ? 'fr-buddy-box sm' : 'fr-buddy-box');
            box.appendChild(bImg);
            unit.appendChild(box);
        }
        stage.appendChild(unit);
        return stage;
    }

    function buildFlameBadge(days) {
        const count = Number(days || 0);
        const wrap = el('span', 'fr-flame' + (count <= 0 ? ' off' : ''));
        wrap.title = count + ' day streak';
        wrap.appendChild(buildFlameSvg(count <= 0));
        wrap.appendChild(el('span', '', String(count)));
        return wrap;
    }

    // ------------------------------------------------------------------
    // Toast & Modal helpers
    // ------------------------------------------------------------------
    function showToast(msg, isError) {
        const toast = document.getElementById('toast');
        if (!toast || !msg) return;
        toast.textContent = String(msg);
        toast.classList.toggle('error', Boolean(isError));
        toast.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove('show'), 2800);
    }

    function openModal(title, builderFn, modalKind) {
        const backdrop = document.getElementById('friends-modal');
        const titleEl = document.getElementById('fr-modal-title');
        const bodyEl = document.getElementById('fr-modal-body');
        if (!backdrop || !titleEl || !bodyEl) return;
        ui.activeModal = modalKind || null;
        titleEl.textContent = title;
        clear(bodyEl);
        builderFn(bodyEl);
        backdrop.classList.remove('hidden');
    }

    function closeModal() {
        ui.activeModal = null;
        const backdrop = document.getElementById('friends-modal');
        if (backdrop) backdrop.classList.add('hidden');
    }

    // ------------------------------------------------------------------
    // Data helpers & Next-Goal Progress Math (1 / 7 / 30 / 100)
    // ------------------------------------------------------------------
    function tierProgress(friend) {
        const days = Number(friend.friendship_days ?? friend.streak_days ?? 0);
        if (days >= 100) {
            return {
                pct: 100,
                label: friend.is_lucky_friend ? 'Lucky active' : 'Hyper · Max tier',
                short: '100/100',
                nextTier: 'hyper',
            };
        }
        if (days >= 30) {
            return {
                pct: Math.round((days / 100) * 100),
                label: (100 - days) + 'd to Hyper',
                short: days + '/100',
                nextTier: 'hyper',
            };
        }
        if (days >= 7) {
            return {
                pct: Math.round((days / 30) * 100),
                label: (30 - days) + 'd to Ultra',
                short: days + '/30',
                nextTier: 'ultra',
            };
        }
        return {
            pct: Math.round((days / 7) * 100),
            label: Math.max(1, 7 - days) + 'd to Great',
            short: days + '/7',
            nextTier: 'great',
        };
    }

    function getState() {
        return (payload && payload.state) || {
            friends: [],
            unclaimed_gifts: [],
            gifts_sent_today: 0,
            daily_gift_send_cap: 5,
            unclaimed_hyper_rewards: 0,
            unclaimed_lucky_rewards: 0,
            sent_today_ids: [],
        };
    }

    function unclaimedSenderIds() {
        const st = getState();
        const set = new Set();
        (st.unclaimed_gifts || []).forEach((g) => {
            if (g && g.sender_id) set.add(String(g.sender_id));
        });
        return set;
    }

    function friendPriority(f, waitingIds) {
        if (waitingIds.has(f.user_id)) return 0;
        if (f.flame_at_risk && !f.gift_sent_today) return 1;
        if (f.is_lucky_friend) return 2;
        if (!f.gift_sent_today) return 3;
        return 4;
    }

    function filteredFriends() {
        const st = getState();
        const waitingIds = unclaimedSenderIds();
        let list = Array.isArray(st.friends) ? st.friends.slice() : [];
        if (ui.tierFilter !== 'all') {
            list = list.filter((f) => f.friendship_tier === ui.tierFilter);
        }
        if (ui.sortBy === 'days') {
            list.sort((a, b) => (b.friendship_days || 0) - (a.friendship_days || 0));
        } else if (ui.sortBy === 'streak') {
            list.sort((a, b) => (b.flame_days || 0) - (a.flame_days || 0));
        } else if (ui.sortBy === 'name') {
            list.sort((a, b) => String(a.display_name || '').localeCompare(String(b.display_name || '')));
        } else {
            list.sort((a, b) => friendPriority(a, waitingIds) - friendPriority(b, waitingIds)
                || (b.friendship_days || 0) - (a.friendship_days || 0));
        }
        return list;
    }

    function selectedFriend() {
        if (!ui.selectedId) return null;
        const friends = getState().friends || [];
        return friends.find((f) => f.user_id === ui.selectedId) || null;
    }

    // ------------------------------------------------------------------
    // Bridge calls
    // ------------------------------------------------------------------
    function callBridge(method, args, onSyncReturn) {
        if (!friendsBridge || typeof friendsBridge[method] !== 'function') {
            showToast('Friends bridge is not connected yet.', true);
            return;
        }
        busy = true;
        render();
        const cb = (res) => {
            if (res && res.pending) return;
            busy = false;
            if (onSyncReturn) {
                onSyncReturn(res);
            } else if (res && typeof res === 'object' && 'registered' in res) {
                applyPayload(res);
            } else {
                render();
            }
        };
        friendsBridge[method](...(args || []), cb);
    }

    function startUnwrapAction(method) {
        if (busy) return;
        clearTimeout(unwrapTimer);
        ui.unwrapPhase = 'spinning';
        ui.unwrapStartedAt = Date.now();
        ui.lastRewards = [];
        render();
        callBridge(method, []);
    }

    function applyPayload(next) {
        if (!next || typeof next !== 'object') return;
        payload = next;
        busy = false;

        // Track senders who gifted us today so we can flip them to "Gift back" after claiming.
        const st = getState();
        (st.unclaimed_gifts || []).forEach((g) => {
            if (g && g.sender_id) {
                ui.recentSendersToday[g.sender_id] = {
                    user_id: g.sender_id,
                    display_name: g.sender_name || g.sender_label || 'Friend',
                    trainer_sprite: g.sender_sprite || '',
                };
            }
        });

        // If selected friend was removed, close drawer cleanly.
        if (ui.selectedId && !selectedFriend()) {
            ui.selectedId = null;
            ui.drawerOpen = false;
        }

        // Handle in-place gift unwrap reveal after the spin finishes cleanly.
        if (
            Array.isArray(next.claimed_rewards)
            && next.claimed_rewards.length > 0
            && ['claim_gifts', 'claim_hyper', 'claim_lucky'].includes(next.action)
        ) {
            ui.lastRewards = next.claimed_rewards;
            ui.lastClaimedSenders = Array.isArray(next.claimed_sender_ids) ? next.claimed_sender_ids : [];
            const elapsed = Date.now() - ui.unwrapStartedAt;
            const waitMs = Math.max(0, 950 - elapsed);
            clearTimeout(unwrapTimer);
            unwrapTimer = setTimeout(() => {
                ui.unwrapPhase = 'revealed';
                render();
            }, waitMs);
            render();
            return;
        }

        if (ui.unwrapPhase === 'spinning' && ['claim_gifts', 'claim_hyper', 'claim_lucky'].includes(next.action)) {
            ui.unwrapPhase = 'idle';
        }

        if (next.error) {
            showToast(next.error, true);
        } else if (next.message && next.action && next.action !== 'sync') {
            showToast(next.message, false);
        }
        render();
        if (ui.activeModal === 'add_friend' || (next.created_invite && !next.error)) {
            openAddFriendModal();
        }
    }

    // ------------------------------------------------------------------
    // Render: Sidebar (Tier list, Sort by, Bottom-left You+Buddy, + Add friend)
    // ------------------------------------------------------------------
    function renderSidebar() {
        const body = document.getElementById('friends-sidebar');
        const foot = document.getElementById('friends-sidebar-foot');
        if (!body || !foot) return;
        clear(body);
        clear(foot);

        const reg = Boolean(payload && payload.registered);
        const st = getState();
        const friends = st.friends || [];
        const acct = (payload && payload.account) || {};

        if (reg) {
            // Tier group
            const tierGroup = el('div', 'fr-side-group');
            tierGroup.appendChild(el('div', 'fr-side-label', 'Tier'));
            const tiers = [
                ['all', 'All', friends.length, null],
                ['hyper', 'Hyper', friends.filter((f) => f.friendship_tier === 'hyper').length, 'master-ball'],
                ['ultra', 'Ultra', friends.filter((f) => f.friendship_tier === 'ultra').length, 'ultra-ball'],
                ['great', 'Great', friends.filter((f) => f.friendship_tier === 'great').length, 'great-ball'],
                ['good', 'Good', friends.filter((f) => f.friendship_tier === 'good').length, 'poke-ball'],
            ];
            tiers.forEach(([key, label, count, ballSlug]) => {
                const isActive = ui.tierFilter === key;
                const btn = el('button', 'px-nav fr-nav-item' + (isActive ? ' current' : ''));
                btn.type = 'button';
                if (isActive) btn.setAttribute('aria-current', 'true');
                const left = el('span', 'fr-nav-left');
                if (ballSlug) {
                    const ico = el('span', 'fr-ico-14 fr-sprite-el');
                    ico.appendChild(itemImg(ballSlug, ''));
                    left.appendChild(ico);
                }
                left.appendChild(el('span', '', label));
                btn.appendChild(left);
                btn.appendChild(el('span', 'fr-nav-cnt', String(count)));
                btn.addEventListener('click', () => {
                    ui.tierFilter = key;
                    render();
                });
                tierGroup.appendChild(btn);
            });
            body.appendChild(tierGroup);

            // Sort by group
            const sortGroup = el('div', 'fr-side-group');
            sortGroup.appendChild(el('div', 'fr-side-label', 'Sort by'));
            const sorts = [
                ['priority', 'Priority'],
                ['days', 'Days'],
                ['streak', 'Streak'],
                ['name', 'Name'],
            ];
            sorts.forEach(([key, label]) => {
                const isActive = ui.sortBy === key;
                const btn = el('button', 'px-nav fr-nav-item' + (isActive ? ' current' : ''));
                btn.type = 'button';
                if (isActive) btn.setAttribute('aria-current', 'true');
                btn.appendChild(el('span', '', label));
                btn.addEventListener('click', () => {
                    ui.sortBy = key;
                    render();
                });
                sortGroup.appendChild(btn);
            });
            body.appendChild(sortGroup);

            // Bottom-left You + Buddy Profile preview card (links to Ankimon Profile!)
            const selfBtn = el('button', 'px-notch fr-self-card');
            selfBtn.type = 'button';
            selfBtn.title = 'Open your Profile';
            selfBtn.appendChild(buildDuo(acct.trainer_sprite, acct.buddy_pokemon, true));

            const info = el('div', 'fr-self-info');
            const nameLine = el('div', 'fr-self-name');
            nameLine.appendChild(el('span', '', acct.display_name || 'Trainer'));
            if (acct.tag_code) {
                nameLine.appendChild(el('span', 'fr-self-tag', '#' + acct.tag_code));
            }
            info.appendChild(nameLine);
            const sent = Number(st.gifts_sent_today || 0);
            const cap = Number(st.daily_gift_send_cap || 5);
            info.appendChild(el('div', 'fr-self-sub', 'Sent ' + sent + '/' + cap + ' · Profile →'));
            selfBtn.appendChild(info);
            selfBtn.addEventListener('click', () => {
                if (navBridge && typeof navBridge.openProfile === 'function') {
                    navBridge.openProfile();
                } else {
                    showToast('Profile screen is available inside Anki.');
                }
            });
            foot.appendChild(selfBtn);

            // + Add friend + quiet Server settings button
            const row = el('div', 'fr-foot-actions');
            const addBtn = el('button', 'px-button', '+ Add friend');
            addBtn.type = 'button';
            addBtn.addEventListener('click', openAddFriendModal);
            row.appendChild(addBtn);

            const connBtn = el('button', 'px-button fr-conn-btn', '⚙');
            connBtn.type = 'button';
            connBtn.title = 'Friends server & account settings';
            connBtn.setAttribute('aria-label', 'Friends server settings');
            connBtn.addEventListener('click', openConnectionModal);
            row.appendChild(connBtn);
            foot.appendChild(row);
        } else {
            const note = el('div', 'fr-side-label', 'Connect to start');
            body.appendChild(note);
        }
    }

    // ------------------------------------------------------------------
    // Render: Fixed-height 40px Senders Top Bar (Open on LEFT, zero jump!)
    // ------------------------------------------------------------------
    function renderTopStrip() {
        const wrap = document.getElementById('friends-strip');
        if (!wrap) return;
        clear(wrap);
        if (!payload || !payload.registered) return;

        const st = getState();
        const strip = el('div', 'fr-gifts-strip');

        // 1. Turning + Sparkling unwrap phase
        if (ui.unwrapPhase === 'spinning') {
            const center = el('div', 'fr-unwrap-center');
            const spinWrap = el('div', 'fr-spin-wrap');
            const spinGift = el('div', 'fr-spin-gift');
            spinGift.appendChild(buildGiftSvg());
            spinWrap.appendChild(spinGift);
            const sparkSpecs = [
                ['-24px', '-14px', '#58a6ff', '0.42s'], ['24px', '-15px', '#f1f5fb', '0.44s'],
                ['-30px', '5px', '#ffce63', '0.48s'], ['30px', '5px', '#58a6ff', '0.46s'],
                ['-16px', '-18px', '#f1f5fb', '0.5s'], ['18px', '14px', '#ffce63', '0.52s'],
            ];
            sparkSpecs.forEach(([dx, dy, sc, sd]) => {
                const sp = el('span', 'fr-spark');
                sp.style.setProperty('--dx', dx);
                sp.style.setProperty('--dy', dy);
                sp.style.setProperty('--sc', sc);
                sp.style.setProperty('--sd', sd);
                spinWrap.appendChild(sp);
            });
            center.appendChild(spinWrap);
            center.appendChild(el('span', 'fr-self-sub', 'Opening gifts…'));
            strip.appendChild(center);
            wrap.appendChild(strip);
            return;
        }

        // 2. Revealed compact reward chips (Done sits cleanly on the left beside them!)
        if (ui.unwrapPhase === 'revealed') {
            const row = el('div', 'fr-gifts-strip-scroll');
            ui.lastRewards.forEach((r, idx) => {
                const rarCls = r.rarity === 'jackpot' || r.rarity === 'lucky'
                    ? 'rar-rare'
                    : (r.rarity === 'rare' || r.rarity === 'uncommon' ? 'rar-blue' : '');
                const wrapTile = el('span', 'fr-loot-wrap');
                wrapTile.style.setProperty('--ld', (idx * 0.08) + 's');
                wrapTile.title = r.label || '';
                const tile = el('span', 'px-notch fr-loot-tile' + (rarCls ? ' ' + rarCls : ''));
                tile.appendChild(el('span', 'fr-loot-qty', r.short || ''));
                const ico = el('span', 'fr-ico-16 fr-sprite-el');
                ico.appendChild(itemImg(r.item || 'poke-ball', r.item_name || ''));
                tile.appendChild(ico);
                tile.appendChild(el('span', 'fr-sprites-off-label', r.item_name || ''));
                wrapTile.appendChild(tile);
                row.appendChild(wrapTile);
            });

            const doneBtn = el('button', 'px-button fr-open-btn', 'Done');
            doneBtn.type = 'button';
            doneBtn.addEventListener('click', () => {
                ui.unwrapPhase = 'idle';
                render();
            });
            row.appendChild(doneBtn);
            strip.appendChild(row);
            wrap.appendChild(strip);
            return;
        }

        // 3. Idle Senders strip — Open (N) stays on the LEFT side!
        const waitingGifts = st.unclaimed_gifts || [];
        const hyperCount = Number(st.unclaimed_hyper_rewards || 0);
        const luckyCount = Number(st.unclaimed_lucky_rewards || 0);
        const friends = st.friends || [];
        const sentCount = Number(st.gifts_sent_today || 0);
        const sendCap = Number(st.daily_gift_send_cap || 5);
        const allSent = friends.length > 0 && (sentCount >= sendCap || friends.every((f) => f.gift_sent_today));

        if (waitingGifts.length === 0 && hyperCount === 0 && luckyCount === 0 && allSent) {
            const doneBanner = el('div', 'fr-all-done');
            const fire = el('span', 'fr-ico-18 fr-sprite-el');
            const fireImg = document.createElement('img');
            fireImg.src = '../addon_sprites/items/campfire.png';
            fireImg.alt = '';
            fire.appendChild(fireImg);
            doneBanner.appendChild(fire);
            const msg = el('span');
            msg.appendChild(el('strong', '', 'All gifts exchanged for today.'));
            msg.appendChild(document.createTextNode(' See you tomorrow.'));
            doneBanner.appendChild(msg);
            strip.appendChild(doneBanner);
        } else {
            // Left-aligned action buttons first so Open never shifts to the right!
            if (waitingGifts.length > 0) {
                const openBtn = el('button', 'px-button primary fr-open-btn', 'Open (' + waitingGifts.length + ')');
                openBtn.type = 'button';
                openBtn.disabled = busy;
                openBtn.addEventListener('click', () => startUnwrapAction('claimGifts'));
                strip.appendChild(openBtn);
            }
            if (luckyCount > 0) {
                const luckyBtn = el('button', 'px-button primary fr-open-btn', 'Lucky (' + luckyCount + ')');
                luckyBtn.type = 'button';
                luckyBtn.disabled = busy;
                luckyBtn.addEventListener('click', () => startUnwrapAction('claimLuckyRewards'));
                strip.appendChild(luckyBtn);
            }
            if (hyperCount > 0) {
                const hyperBtn = el('button', 'px-button primary fr-open-btn', 'Hyper (' + hyperCount + ')');
                hyperBtn.type = 'button';
                hyperBtn.disabled = busy;
                hyperBtn.addEventListener('click', () => startUnwrapAction('claimHyperRewards'));
                strip.appendChild(hyperBtn);
            }

            const scroll = el('div', 'fr-gifts-strip-scroll');
            const seen = new Set();

            // Waiting gift senders (mini trainer avatar + name, NO gift icons!)
            waitingGifts.forEach((g) => {
                const sid = String(g.sender_id || '');
                if (!sid || seen.has(sid)) return;
                seen.add(sid);
                const btn = el('button', 'px-notch fr-sender-btn');
                btn.type = 'button';
                btn.title = 'Open waiting gifts';
                btn.appendChild(trainerImg(g.sender_sprite, g.sender_name || 'Friend', 'fr-sender-avatar fr-sprite-el'));
                btn.appendChild(el('span', '', g.sender_name || 'Friend'));
                btn.addEventListener('click', () => startUnwrapAction('claimGifts'));
                scroll.appendChild(btn);
            });

            // Senders we already opened today -> flip cleanly into "Gift <name> back"
            Object.values(ui.recentSendersToday).forEach((s) => {
                if (seen.has(s.user_id)) return;
                seen.add(s.user_id);
                const friend = friends.find((f) => f.user_id === s.user_id);
                if (!friend) return;
                const canGiftBack = !friend.gift_sent_today && sentCount < sendCap;
                const btn = el(
                    'button',
                    'px-notch fr-sender-btn' + (canGiftBack ? ' flip-back' : ' opened')
                );
                btn.type = 'button';
                btn.appendChild(trainerImg(friend.trainer_sprite, friend.display_name, 'fr-sender-avatar fr-sprite-el'));
                btn.appendChild(el('span', '', canGiftBack ? ('Gift ' + friend.display_name + ' back') : friend.display_name));
                btn.addEventListener('click', () => {
                    if (canGiftBack) {
                        callBridge('sendGift', [friend.user_id]);
                    } else {
                        ui.selectedId = friend.user_id;
                        ui.drawerOpen = true;
                        render();
                    }
                });
                scroll.appendChild(btn);
            });

            strip.appendChild(scroll);
        }

        const rightBox = el('div', 'fr-strip-right');
        const refreshBtn = el('button', 'px-button fr-refresh-mini', busy ? 'Syncing…' : 'Refresh');
        refreshBtn.type = 'button';
        refreshBtn.disabled = busy;
        refreshBtn.addEventListener('click', () => callBridge('syncState', [true]));
        rightBox.appendChild(refreshBtn);
        strip.appendChild(rightBox);

        wrap.appendChild(strip);
    }

    // ------------------------------------------------------------------
    // Render: Main Content (Setup card OR P6 Minimal Borderless Grid)
    // ------------------------------------------------------------------
    function renderSetupCard(container) {
        const cfg = (payload && payload.config) || {};
        const officialUrl = cfg.production_preset || 'https://ankimon-backend.nozomi-home.art';
        const localUrl = cfg.local_preset || 'http://127.0.0.1:8080';
        const currentUrl = cfg.api_url || officialUrl;
        const isCustomUrl = currentUrl !== officialUrl;

        const card = el('div', 'px-panel fr-setup-card');
        card.appendChild(el('h3', '', 'Join Ankimon Friends'));
        card.appendChild(el(
            'p',
            'fr-setup-copy',
            'Pick a trainer name to share daily gifts, streaks, and your Buddy Pokémon with friends.'
        ));

        const nameField = el('div', 'fr-form-field');
        const nameLbl = el('label', '', 'Trainer name');
        nameLbl.htmlFor = 'fr-reg-name';
        const nameBox = el('div', 'px-field fr-input-box');
        const nameInput = document.createElement('input');
        nameInput.id = 'fr-reg-name';
        nameInput.type = 'text';
        nameInput.maxLength = 24;
        nameInput.value = cfg.default_display_name || 'Trainer';
        nameBox.appendChild(nameInput);
        nameField.appendChild(nameLbl);
        nameField.appendChild(nameBox);
        card.appendChild(nameField);

        const urlInput = document.createElement('input');
        urlInput.id = 'fr-reg-url';
        urlInput.type = 'text';
        urlInput.value = currentUrl;

        const hdrInput = document.createElement('input');
        hdrInput.id = 'fr-reg-hdr';
        hdrInput.type = 'text';
        hdrInput.value = cfg.client_header || 'dev-local';

        const submitRow = el('div', 'fr-row-actions');
        const regBtn = el('button', 'px-button primary', busy ? 'Creating profile…' : 'Create Friends Profile');
        regBtn.type = 'button';
        regBtn.disabled = busy;
        regBtn.addEventListener('click', () => {
            callBridge('registerTrainer', [nameInput.value, urlInput.value, hdrInput.value]);
        });
        submitRow.appendChild(regBtn);
        card.appendChild(submitRow);

        // Server selection stays hidden for regular players; developers can expand it when testing locally.
        const adv = document.createElement('details');
        adv.className = 'fr-dev-details';
        if (isCustomUrl) adv.open = true;
        adv.appendChild(el('summary', 'fr-dev-summary', 'Custom server (advanced)'));

        const advBody = el('div', 'fr-dev-body');
        const urlField = el('div', 'fr-form-field');
        const urlLbl = el('label', '', 'Server URL');
        urlLbl.htmlFor = 'fr-reg-url';
        const urlBox = el('div', 'px-field fr-input-box');
        urlBox.appendChild(urlInput);
        urlField.appendChild(urlLbl);
        urlField.appendChild(urlBox);

        const presetRow = el('div', 'fr-row-actions');
        const prodBtn = el('button', 'px-button', 'Official server');
        prodBtn.type = 'button';
        prodBtn.addEventListener('click', () => {
            urlInput.value = officialUrl;
        });
        const localBtn = el('button', 'px-button', 'Local (127.0.0.1:8080)');
        localBtn.type = 'button';
        localBtn.addEventListener('click', () => {
            urlInput.value = localUrl;
            hdrInput.value = 'dev-local';
        });
        presetRow.appendChild(prodBtn);
        presetRow.appendChild(localBtn);
        urlField.appendChild(presetRow);
        advBody.appendChild(urlField);

        const hdrField = el('div', 'fr-form-field');
        const hdrLbl = el('label', '', 'Client header (X-Ankimon-Client)');
        hdrLbl.htmlFor = 'fr-reg-hdr';
        const hdrBox = el('div', 'px-field fr-input-box');
        hdrBox.appendChild(hdrInput);
        hdrField.appendChild(hdrLbl);
        hdrField.appendChild(hdrBox);
        advBody.appendChild(hdrField);

        adv.appendChild(advBody);
        card.appendChild(adv);

        container.appendChild(card);
    }

    function renderGrid() {
        const container = document.getElementById('friends-content');
        if (!container) return;
        clear(container);

        if (!payload || !payload.registered) {
            renderSetupCard(container);
            return;
        }

        const list = filteredFriends();
        if (list.length === 0) {
            const empty = el('div', 'fr-empty');
            const total = (getState().friends || []).length;
            empty.appendChild(el(
                'p',
                '',
                total === 0
                    ? 'No friends yet. Share an invite code or paste a friend code to get started.'
                    : 'No friends in this tier yet.'
            ));
            if (total === 0) {
                const addBtn = el('button', 'px-button primary', '+ Add friend');
                addBtn.type = 'button';
                addBtn.addEventListener('click', openAddFriendModal);
                empty.appendChild(addBtn);
            }
            container.appendChild(empty);
            return;
        }

        const grid = el('div', 'fr-grid');
        list.forEach((f) => {
            const isSel = ui.drawerOpen && ui.selectedId === f.user_id;
            const cell = el('div', 'px-notch fr-cell' + (isSel ? ' selected' : ''));
            cell.tabIndex = 0;
            cell.setAttribute('role', 'button');
            cell.setAttribute('aria-pressed', isSel ? 'true' : 'false');

            // Pure P6 minimal tile: Trainer + Buddy, Name, quiet red streak (ZERO corner clutter!)
            cell.appendChild(buildDuo(f.trainer_sprite, f.buddy_pokemon, false));
            cell.appendChild(el('div', 'fr-cell-name', f.display_name));
            cell.appendChild(buildFlameBadge(f.flame_days));

            const selectFn = () => {
                ui.selectedId = f.user_id;
                ui.drawerOpen = true;
                render();
            };
            cell.addEventListener('click', selectFn);
            cell.addEventListener('keydown', (ev) => {
                if (ev.key === 'Enter' || ev.key === ' ') {
                    ev.preventDefault();
                    selectFn();
                }
            });
            grid.appendChild(cell);
        });

        container.appendChild(grid);
    }

    // ------------------------------------------------------------------
    // Render: Right PC Detail Drawer (Same 84/42 scale, centered ring, Unfriend bottom-right)
    // ------------------------------------------------------------------
    function renderDrawer() {
        const drawer = document.getElementById('friends-drawer');
        if (!drawer) return;
        const f = ui.drawerOpen ? selectedFriend() : null;
        if (!f || !payload || !payload.registered) {
            drawer.classList.add('hidden');
            clear(drawer);
            return;
        }

        drawer.classList.remove('hidden');
        clear(drawer);

        // Close X — deselects all friends cleanly!
        const closeBtn = el('button', 'fr-drawer-close', '×');
        closeBtn.type = 'button';
        closeBtn.setAttribute('aria-label', 'Close friend details');
        closeBtn.addEventListener('click', () => {
            ui.drawerOpen = false;
            ui.selectedId = null;
            render();
        });
        drawer.appendChild(closeBtn);

        // Same 84/42 Trainer + Buddy scale (does NOT enlarge when clicked open!)
        const portrait = el('div', 'fr-drawer-portrait');
        portrait.appendChild(buildDuo(f.trainer_sprite, f.buddy_pokemon, false));
        drawer.appendChild(portrait);

        // Centered identity
        const ident = el('div', 'fr-drawer-identity');
        const nameRow = el('div', 'fr-drawer-name-row');
        nameRow.appendChild(el('h3', 'fr-drawer-name', f.display_name));
        nameRow.appendChild(el('span', 'fr-drawer-tag', '#' + f.tag_code));
        ident.appendChild(nameRow);

        const tierRow = el('div', 'fr-drawer-tier');
        const ballWrap = el('span', 'fr-ico-14 fr-sprite-el');
        ballWrap.appendChild(itemImg(TIER_BALL_SLUG[f.friendship_tier] || 'poke-ball', ''));
        tierRow.appendChild(ballWrap);
        const tierTxt = (TIER_LABEL[f.friendship_tier] || 'Good') + ' Friend' + (f.is_lucky_friend ? ' · Lucky' : '');
        tierRow.appendChild(el('span', '', tierTxt));
        ident.appendChild(tierRow);
        drawer.appendChild(ident);

        // Buddy + Streak stats
        const stats = el('div', 'fr-drawer-stats');
        const buddyRow = el('div', 'fr-stat-row');
        buddyRow.appendChild(el('span', 'fr-stat-k', 'Buddy'));
        const buddyVal = el('span', 'fr-stat-v');
        if (f.buddy_pokemon && f.buddy_pokemon.name) {
            buddyVal.appendChild(el('span', f.buddy_pokemon.shiny ? 'px-shiny' : '', f.buddy_pokemon.name));
            buddyVal.appendChild(document.createTextNode(' L.' + f.buddy_pokemon.level));
        } else {
            buddyVal.textContent = 'None set';
        }
        buddyRow.appendChild(buddyVal);
        stats.appendChild(buddyRow);

        const streakRow = el('div', 'fr-stat-row');
        streakRow.appendChild(el('span', 'fr-stat-k', 'Streak'));
        streakRow.appendChild(buildFlameBadge(f.flame_days));
        stats.appendChild(streakRow);
        drawer.appendChild(stats);

        // Centered Poké Ball progress ring toward NEXT tier
        const prog = tierProgress(f);
        const r = 23;
        const circ = 2 * Math.PI * r;
        const offset = circ * (1 - prog.pct / 100);

        const ringBox = el('div', 'fr-ring-centered');
        const ringWrap = el('div', 'fr-ring-wrap');
        const svg = svgEl('svg', { viewBox: '0 0 56 56', 'aria-hidden': 'true' });
        svg.appendChild(svgEl('circle', {
            cx: 28, cy: 28, r: r, fill: 'none', stroke: 'var(--line-soft)', 'stroke-width': 4.5,
        }));
        svg.appendChild(svgEl('circle', {
            cx: 28, cy: 28, r: r, fill: 'none', stroke: 'var(--accent-blue)', 'stroke-width': 4.5,
            'stroke-dasharray': circ.toFixed(1),
            'stroke-dashoffset': offset.toFixed(1),
            transform: 'rotate(-90 28 28)',
        }));
        ringWrap.appendChild(svg);

        const ringCenter = el('span', 'fr-ring-center');
        const nextBall = el('span', 'fr-ico-18 fr-sprite-el');
        nextBall.appendChild(itemImg(TIER_BALL_SLUG[prog.nextTier] || 'poke-ball', ''));
        ringCenter.appendChild(nextBall);
        ringWrap.appendChild(ringCenter);
        ringBox.appendChild(ringWrap);
        ringBox.appendChild(el('div', 'fr-ring-label', prog.label));
        ringBox.appendChild(el('div', 'fr-ring-sub', prog.short + ' days'));
        drawer.appendChild(ringBox);

        // Centered larger blue Send gift button (NO gift icon, NO 2/5!)
        const st = getState();
        const waitingIds = unclaimedSenderIds();
        const sentMeToday = waitingIds.has(f.user_id) || Boolean(ui.recentSendersToday[f.user_id]);
        const canSend = !f.gift_sent_today && Number(st.gifts_sent_today || 0) < Number(st.daily_gift_send_cap || 5);
        const sendLabel = f.gift_sent_today ? 'Sent today' : (sentMeToday ? 'Gift back' : 'Send gift');

        const actions = el('div', 'fr-drawer-actions');
        const sendBtn = el('button', 'px-button' + (f.gift_sent_today ? '' : ' primary') + ' fr-send-hero', sendLabel);
        sendBtn.type = 'button';
        sendBtn.disabled = busy || !canSend;
        sendBtn.addEventListener('click', () => callBridge('sendGift', [f.user_id]));
        actions.appendChild(sendBtn);

        if (waitingIds.has(f.user_id)) {
            const openBtn = el('button', 'px-button fr-secondary-btn', 'Open waiting gift');
            openBtn.type = 'button';
            openBtn.disabled = busy;
            openBtn.addEventListener('click', () => startUnwrapAction('claimGifts'));
            actions.appendChild(openBtn);
        }
        drawer.appendChild(actions);

        // Unfriend tucked cleanly at bottom-right
        const foot = el('div', 'fr-drawer-footer');
        const unfriendBtn = el('button', 'px-button fr-danger-btn', 'Unfriend');
        unfriendBtn.type = 'button';
        unfriendBtn.addEventListener('click', () => openUnfriendModal(f));
        foot.appendChild(unfriendBtn);
        drawer.appendChild(foot);
    }

    // ------------------------------------------------------------------
    // Modals: Add Friend, Connection/Account, Short 2-button Unfriend
    // ------------------------------------------------------------------
    function openAddFriendModal() {
        openModal('Add friend', (body) => {
            body.appendChild(el('p', 'fr-setup-copy', 'Create a 24-hour invite code or enter a friend\'s 10-character code.'));

            const activeInvites = (payload && payload.active_invites) || [];
            const created = payload && payload.created_invite && payload.created_invite.invite_code;
            const latestCode = (activeInvites.length > 0 ? activeInvites[0].invite_code : '') || created || '';

            const codeRow = el('div', 'px-notch fr-code-row');
            codeRow.appendChild(el('span', 'fr-code-mono', latestCode || 'No active invite yet'));
            const codeBtns = el('div', 'fr-row-actions');
            if (latestCode) {
                const copyBtn = el('button', 'px-button', 'Copy');
                copyBtn.type = 'button';
                copyBtn.addEventListener('click', () => {
                    callBridge('copyText', [latestCode], (res) => {
                        showToast((res && res.message) || 'Invite code copied.');
                    });
                });
                codeBtns.appendChild(copyBtn);
            }
            const genBtn = el('button', 'px-button', busy ? 'Creating…' : (latestCode ? 'New code' : 'Create code'));
            genBtn.type = 'button';
            genBtn.disabled = busy;
            genBtn.addEventListener('click', () => {
                genBtn.disabled = true;
                genBtn.textContent = 'Creating…';
                callBridge('createInvite', []);
            });
            codeBtns.appendChild(genBtn);
            codeRow.appendChild(codeBtns);
            body.appendChild(codeRow);

            const field = el('div', 'px-field fr-input-box');
            const input = document.createElement('input');
            input.type = 'text';
            input.maxLength = 16;
            input.placeholder = 'Enter 10-character friend code';
            field.appendChild(input);
            body.appendChild(field);

            const foot = el('div', 'fr-row-actions end');
            const cancelBtn = el('button', 'px-button', 'Cancel');
            cancelBtn.type = 'button';
            cancelBtn.addEventListener('click', closeModal);
            const addBtn = el('button', 'px-button primary', 'Add friend');
            addBtn.type = 'button';
            addBtn.addEventListener('click', () => {
                const code = (input.value || '').trim().toUpperCase();
                if (!code) {
                    showToast('Enter an invite code first.', true);
                    return;
                }
                closeModal();
                callBridge('redeemInvite', [code]);
            });
            foot.appendChild(cancelBtn);
            foot.appendChild(addBtn);
            body.appendChild(foot);
        }, 'add_friend');
    }

    function openUnfriendModal(friend) {
        // Strictly ONLY Cancel and Yes, unfriend — no Close button!
        openModal('Unfriend ' + friend.display_name + '?', (body) => {
            const p = el('p', 'fr-setup-copy');
            p.appendChild(document.createTextNode('Are you sure you want to remove '));
            p.appendChild(el('strong', '', friend.display_name + ' #' + friend.tag_code));
            p.appendChild(document.createTextNode(' from your friends list?'));
            body.appendChild(p);

            const foot = el('div', 'fr-row-actions end');
            const cancelBtn = el('button', 'px-button', 'Cancel');
            cancelBtn.type = 'button';
            cancelBtn.addEventListener('click', closeModal);
            const confirmBtn = el('button', 'px-button fr-danger-btn', 'Yes, unfriend');
            confirmBtn.type = 'button';
            confirmBtn.addEventListener('click', () => {
                closeModal();
                callBridge('removeFriend', [friend.user_id]);
            });
            foot.appendChild(cancelBtn);
            foot.appendChild(confirmBtn);
            body.appendChild(foot);
        }, 'unfriend');
    }

    function openConnectionModal() {
        const cfg = (payload && payload.config) || {};
        const acct = (payload && payload.account) || {};
        const officialUrl = cfg.production_preset || 'https://ankimon-backend.nozomi-home.art';
        const localUrl = cfg.local_preset || 'http://127.0.0.1:8080';
        const currentUrl = cfg.api_url || officialUrl;
        const isCustomUrl = currentUrl !== officialUrl;

        openModal('Friends profile & settings', (body) => {
            const nameField = el('div', 'fr-form-field');
            nameField.appendChild(el('label', '', 'Display name'));
            const nameBox = el('div', 'px-field fr-input-box');
            const nameInput = document.createElement('input');
            nameInput.type = 'text';
            nameInput.maxLength = 24;
            nameInput.value = acct.display_name || '';
            nameBox.appendChild(nameInput);
            nameField.appendChild(nameBox);
            body.appendChild(nameField);

            const adv = document.createElement('details');
            adv.className = 'fr-dev-details';
            if (isCustomUrl) adv.open = true;
            adv.appendChild(el('summary', 'fr-dev-summary', 'Custom server (advanced)'));
            const advBody = el('div', 'fr-dev-body');

            const urlField = el('div', 'fr-form-field');
            urlField.appendChild(el('label', '', 'Server URL'));
            const urlBox = el('div', 'px-field fr-input-box');
            const urlInput = document.createElement('input');
            urlInput.type = 'text';
            urlInput.value = currentUrl;
            urlBox.appendChild(urlInput);
            urlField.appendChild(urlBox);

            const presetRow = el('div', 'fr-row-actions');
            const prodBtn = el('button', 'px-button', 'Official server');
            prodBtn.type = 'button';
            prodBtn.addEventListener('click', () => {
                urlInput.value = officialUrl;
            });
            const localBtn = el('button', 'px-button', 'Local (127.0.0.1:8080)');
            localBtn.type = 'button';
            localBtn.addEventListener('click', () => {
                urlInput.value = localUrl;
                hdrInput.value = 'dev-local';
            });
            presetRow.appendChild(prodBtn);
            presetRow.appendChild(localBtn);
            urlField.appendChild(presetRow);
            advBody.appendChild(urlField);

            const hdrField = el('div', 'fr-form-field');
            hdrField.appendChild(el('label', '', 'Client header (X-Ankimon-Client)'));
            const hdrBox = el('div', 'px-field fr-input-box');
            const hdrInput = document.createElement('input');
            hdrInput.type = 'text';
            hdrInput.value = cfg.client_header || '';
            hdrBox.appendChild(hdrInput);
            hdrField.appendChild(hdrBox);
            advBody.appendChild(hdrField);

            adv.appendChild(advBody);
            body.appendChild(adv);

            const foot = el('div', 'fr-row-actions end');
            const resetBtn = el('button', 'px-button fr-danger-btn', 'Reset local account');
            resetBtn.type = 'button';
            resetBtn.addEventListener('click', () => {
                closeModal();
                callBridge('resetLocalAccount', []);
            });
            const cancelBtn = el('button', 'px-button', 'Cancel');
            cancelBtn.type = 'button';
            cancelBtn.addEventListener('click', closeModal);
            const saveBtn = el('button', 'px-button primary', 'Save');
            saveBtn.type = 'button';
            saveBtn.addEventListener('click', () => {
                closeModal();
                const nextName = (nameInput.value || '').trim();
                const urlChanged = urlInput.value.trim() !== (cfg.api_url || '').trim()
                    || hdrInput.value.trim() !== (cfg.client_header || '').trim();
                if (urlChanged) {
                    callBridge('saveConnection', [urlInput.value, hdrInput.value]);
                } else if (nextName && nextName !== acct.display_name) {
                    callBridge('updateProfile', [nextName]);
                } else {
                    callBridge('syncState', [true]);
                }
            });
            foot.appendChild(resetBtn);
            foot.appendChild(cancelBtn);
            foot.appendChild(saveBtn);
            body.appendChild(foot);
        }, 'connection');
    }

    function render() {
        renderSidebar();
        renderTopStrip();
        renderGrid();
        renderDrawer();
    }

    // ------------------------------------------------------------------
    // Keyboard navigation & Modal backdrop close
    // ------------------------------------------------------------------
    document.addEventListener('keydown', (e) => {
        const modal = document.getElementById('friends-modal');
        const modalOpen = modal && !modal.classList.contains('hidden');
        if (e.key === 'Escape') {
            if (modalOpen) {
                closeModal();
                return;
            }
            if (ui.drawerOpen) {
                ui.drawerOpen = false;
                ui.selectedId = null;
                render();
                return;
            }
        }
        if (modalOpen || (document.activeElement && document.activeElement.tagName === 'INPUT')) return;
        if (!payload || !payload.registered) return;

        if (['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(e.key)) {
            const list = filteredFriends();
            if (!list.length) return;
            e.preventDefault();
            const idx = list.findIndex((f) => f.user_id === ui.selectedId);
            const delta = (e.key === 'ArrowRight' || e.key === 'ArrowDown') ? 1 : -1;
            const nextIdx = idx === -1 ? (delta > 0 ? 0 : list.length - 1) : (idx + delta + list.length) % list.length;
            ui.selectedId = list[nextIdx].user_id;
            ui.drawerOpen = true;
            render();
        }
    });

    const modalEl = document.getElementById('friends-modal');
    if (modalEl) {
        modalEl.addEventListener('click', (e) => {
            if (e.target === modalEl) closeModal();
        });
    }

    // ------------------------------------------------------------------
    // Qt WebChannel boot & live push hooks from shop_obj.py
    // ------------------------------------------------------------------
    window.onFriendsData = function (data) {
        applyPayload(data);
    };

    window.receiveFriendsData = window.onFriendsData;

    window.initializeFriends = function (data) {
        applyPayload(data);
        if (
            data
            && data.registered
            && friendsBridge
            && typeof friendsBridge.syncState === 'function'
        ) {
            friendsBridge.syncState(false, () => {});
        }
    };

    window.setTheme = function (theme) {
        document.body.classList.toggle('light-mode', theme === 'light');
        document.body.classList.toggle('dark-mode', theme !== 'light');
    };

    window.setHideSprites = function (hide) {
        document.body.classList.toggle('ankimon-sprites-hidden', Boolean(hide));
    };

    function boot() {
        if (typeof QWebChannel === 'undefined' || !window.qt || !window.qt.webChannelTransport) {
            if (typeof window.wireNavSwitcher === 'function') window.wireNavSwitcher(null);
            payload = { registered: false, config: {}, account: {}, state: {} };
            render();
            return;
        }
        new QWebChannel(window.qt.webChannelTransport, (channel) => {
            friendsBridge = channel.objects.friends || null;
            navBridge = channel.objects.nav || null;
            if (typeof window.wireNavSwitcher === 'function') {
                window.wireNavSwitcher(navBridge);
            }
            if (friendsBridge && typeof friendsBridge.getCachedState === 'function') {
                friendsBridge.getCachedState((snap) => {
                    applyPayload(snap);
                    if (snap && snap.registered && typeof friendsBridge.syncState === 'function') {
                        friendsBridge.syncState(false, () => {});
                    }
                });
            }
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
