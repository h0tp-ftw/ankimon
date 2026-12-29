// Ankimon Friends screen.
// Builds all DOM nodes via createElement/textContent (zero HTML string injection).

(function () {
    'use strict';

    const SECTIONS = [
        {id: 'friends', label: 'Friends', help: 'View friends, streaks, and send up to 5 daily gifts.'},
        {id: 'gifts', label: 'Gifts', help: 'Open pending gifts from friends and claim Hyper-Friend rewards.'},
        {id: 'invites', label: 'Invites', help: 'Create 24-hour invite codes or redeem a friend\'s code.'},
        {id: 'connection', label: 'Connection', help: 'Configure the Friends backend URL, header, or local profile.'},
    ];

    let bridge = null;
    let model = null;
    let activeSection = 'friends';
    let searchQuery = '';
    let busy = false;
    let confirmRemoveId = null;
    let confirmReset = false;
    let toastTimer = null;

    const navEl = document.getElementById('friends-nav');
    const selectEl = document.getElementById('section-select');
    const titleEl = document.getElementById('section-title');
    const contentEl = document.getElementById('friends-content');
    const searchWrap = document.getElementById('search-wrap');
    const searchInput = document.getElementById('friends-search');
    const clearSearchBtn = document.getElementById('clear-search');
    const refreshBtn = document.getElementById('refresh-btn');
    const helpTextEl = document.getElementById('help-text');
    const helpDetailEl = document.getElementById('help-detail');
    const toastEl = document.getElementById('toast');

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
    }

    function setHelp(primary, detail) {
        if (helpTextEl) helpTextEl.textContent = primary || '';
        if (helpDetailEl) helpDetailEl.textContent = detail || '';
    }

    function bindHelp(node, primary, detail) {
        const show = () => setHelp(primary, detail || '');
        node.addEventListener('mouseenter', show);
        node.addEventListener('focus', show);
        return node;
    }

    function showToast(message, isError) {
        if (!toastEl || !message) return;
        toastEl.textContent = String(message);
        toastEl.classList.toggle('error', Boolean(isError));
        toastEl.classList.add('show');
        if (toastTimer) clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toastEl.classList.remove('show'), 3800);
    }

    function setBusy(nextBusy, statusText) {
        busy = Boolean(nextBusy);
        if (refreshBtn) {
            refreshBtn.disabled = busy || !model || !model.registered;
            refreshBtn.textContent = busy ? 'Syncing…' : 'Refresh';
        }
        if (statusText) setHelp(statusText, '');
    }

    function formatShortTime(iso) {
        if (!iso) return '';
        const d = new Date(iso);
        if (Number.isNaN(d.getTime())) return String(iso);
        return d.toLocaleString(undefined, {
            month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
        });
    }

    function formatHoursLeft(iso) {
        if (!iso) return '';
        const diffMs = new Date(iso).getTime() - Date.now();
        if (Number.isNaN(diffMs)) return '';
        if (diffMs <= 0) return 'Expired';
        const mins = Math.ceil(diffMs / 60000);
        if (mins < 60) return `${mins}m left`;
        const hrs = Math.floor(mins / 60);
        const rem = mins % 60;
        return rem > 0 ? `${hrs}h ${rem}m left` : `${hrs}h left`;
    }

    function invokeBridge(methodName, args, pendingLabel) {
        if (!bridge || typeof bridge[methodName] !== 'function') {
            showToast('Friends bridge is not ready yet.', true);
            return;
        }
        setBusy(true, pendingLabel || 'Talking to the Friends server…');
        bridge[methodName](...args, response => {
            if (!response) {
                setBusy(false);
                return;
            }
            if (response.pending) {
                // Async result will arrive via window.onFriendsData.
                return;
            }
            setBusy(false);
            if (typeof response.registered === 'boolean') {
                applyData(response);
            } else if (response.message) {
                showToast(response.message, !response.ok);
            }
        });
    }

    function buildSectionNav() {
        navEl.replaceChildren();
        selectEl.replaceChildren();

        const state = (model && model.state) || {};
        const friendCount = (state.friends || []).length;
        const giftCount = (state.unclaimed_gifts || []).length + (state.unclaimed_hyper_rewards || 0);
        const inviteCount = ((model && model.active_invites) || []).length;

        SECTIONS.forEach(sec => {
            const btn = el('button', 'px-nav');
            btn.type = 'button';
            btn.dataset.section = sec.id;
            if (sec.id === activeSection) btn.classList.add('current');
            btn.appendChild(el('span', '', sec.label));

            if (sec.id === 'friends' && model && model.registered) {
                btn.appendChild(el('span', 'friends-nav-count', String(friendCount)));
            } else if (sec.id === 'gifts' && giftCount > 0) {
                const alertMark = el('span', 'px-alert');
                alertMark.setAttribute('aria-label', `${giftCount} waiting`);
                btn.appendChild(alertMark);
                btn.appendChild(el('span', 'friends-nav-count', String(giftCount)));
            } else if (sec.id === 'invites' && inviteCount > 0) {
                btn.appendChild(el('span', 'friends-nav-count', String(inviteCount)));
            }

            bindHelp(btn, sec.help);
            btn.addEventListener('click', () => switchSection(sec.id));
            navEl.appendChild(btn);

            const opt = el('option', '', sec.label);
            opt.value = sec.id;
            opt.selected = sec.id === activeSection;
            selectEl.appendChild(opt);
        });
    }

    function switchSection(id) {
        if (!SECTIONS.some(s => s.id === id)) return;
        activeSection = id;
        confirmRemoveId = null;
        confirmReset = false;
        render();
    }

    function renderOnboarding(container) {
        const cfg = (model && model.config) || {};
        const panel = el('section', 'px-panel friends-panel');
        const head = el('div', 'friends-panel-head');
        head.appendChild(el('h3', '', 'Set up your Friends profile'));
        panel.appendChild(head);

        panel.appendChild(el(
            'p',
            'friends-muted',
            'No email or password needed. Registration solves a short proof-of-work challenge and stores a private token locally.'
        ));

        const form = el('form', 'friends-form');
        form.style.marginTop = '16px';

        const nameRow = el('div', 'friends-field-row');
        const nameLabel = el('label', '', 'Trainer display name (2–24 characters)');
        nameLabel.htmlFor = 'reg-name';
        const nameInput = el('input', 'px-field');
        nameInput.id = 'reg-name';
        nameInput.type = 'text';
        nameInput.maxLength = 24;
        nameInput.value = cfg.default_display_name || 'Trainer';
        nameInput.placeholder = 'Trainer name';
        bindHelp(nameInput, 'Visible to friends you invite.', 'Letters, numbers, spaces, underscores, and hyphens.');
        nameRow.append(nameLabel, nameInput);

        const urlRow = el('div', 'friends-field-row');
        const urlLabel = el('label', '', 'Backend Server URL');
        urlLabel.htmlFor = 'reg-url';
        const urlInput = el('input', 'px-field');
        urlInput.id = 'reg-url';
        urlInput.type = 'text';
        urlInput.value = cfg.api_url || 'http://127.0.0.1:8080';
        urlInput.placeholder = 'http://127.0.0.1:8080';
        bindHelp(urlInput, 'Point to your local Docker server for testing.', 'Default local server: http://127.0.0.1:8080');
        urlRow.append(urlLabel, urlInput);

        const hdrRow = el('div', 'friends-field-row');
        const hdrLabel = el('label', '', 'X-Ankimon-Client Header');
        hdrLabel.htmlFor = 'reg-header';
        const hdrInput = el('input', 'px-field');
        hdrInput.id = 'reg-header';
        hdrInput.type = 'text';
        hdrInput.value = cfg.client_header !== undefined ? cfg.client_header : 'dev-local';
        hdrInput.placeholder = 'dev-local';
        bindHelp(hdrInput, 'Matches ANKIMON_CLIENT_HEADER on the server.', 'Local docker compose uses dev-local.');
        hdrRow.append(hdrLabel, hdrInput);

        const actions = el('div', 'friends-actions-row');
        const submitBtn = el('button', 'px-button primary', busy ? 'Registering…' : 'Create Friends Profile');
        submitBtn.type = 'submit';
        submitBtn.disabled = busy;
        bindHelp(submitBtn, 'Register a zero-PII Friends account on this server.');

        const localBtn = el('button', 'px-button', 'Local Dev Preset');
        localBtn.type = 'button';
        localBtn.addEventListener('click', () => {
            urlInput.value = cfg.local_preset || 'http://127.0.0.1:8080';
            hdrInput.value = 'dev-local';
            showToast('Filled local Docker preset.', false);
        });

        const prodBtn = el('button', 'px-button', 'Production URL');
        prodBtn.type = 'button';
        prodBtn.addEventListener('click', () => {
            urlInput.value = cfg.production_preset || 'https://ankimon-backend.nozomi-home.art';
            showToast('Filled production URL. Make sure X-Ankimon-Client matches.', false);
        });

        actions.append(submitBtn, localBtn, prodBtn);
        form.append(nameRow, urlRow, hdrRow, actions);
        form.addEventListener('submit', event => {
            event.preventDefault();
            invokeBridge(
                'registerTrainer',
                [nameInput.value, urlInput.value, hdrInput.value],
                'Solving registration challenge and creating profile…'
            );
        });

        panel.appendChild(form);
        container.appendChild(panel);
    }

    function renderFriendsSection(container) {
        if (!model.registered) {
            renderOnboarding(container);
            return;
        }
        const state = model.state || {};
        const account = model.account || {};
        const friends = state.friends || [];
        const sentToday = Number(state.gifts_sent_today || 0);
        const cap = Number(state.daily_gift_send_cap || 5);
        const sentIds = new Set(state.sent_today_ids || []);
        const pendingCount = (state.unclaimed_gifts || []).length;
        const hyperCount = Number(state.unclaimed_hyper_rewards || 0);

        // Scoreboard summary
        const summaryPanel = el('section', 'px-panel friends-panel');
        const dl = el('dl', 'friends-summary');
        const stats = [
            ['Your Tag', account.full_tag || 'Registered'],
            ['Friends', `${friends.length} / 50`],
            ['Gifts Sent Today', `${sentToday} / ${cap}`],
            ['Waiting Gifts', String(pendingCount + hyperCount)],
        ];
        stats.forEach(([label, val]) => {
            const box = el('div', 'friends-stat');
            box.append(el('dt', '', label), el('dd', '', val));
            dl.appendChild(box);
        });
        summaryPanel.appendChild(dl);
        container.appendChild(summaryPanel);

        // Quick banner if gifts or Hyper rewards are waiting
        if (pendingCount > 0 || hyperCount > 0) {
            const banner = el('section', 'px-panel friends-panel');
            const row = el('div', 'friends-panel-head');
            row.style.marginBottom = '0';
            const parts = [];
            if (pendingCount > 0) parts.push(`${pendingCount} unclaimed gift${pendingCount === 1 ? '' : 's'}`);
            if (hyperCount > 0) parts.push(`${hyperCount} Hyper-Friend reward${hyperCount === 1 ? '' : 's'}`);
            row.appendChild(el('p', 'friends-hyper-text', `Waiting for you: ${parts.join(' and ')}`));
            const openGiftsBtn = el('button', 'px-button primary', 'Open Gifts');
            openGiftsBtn.type = 'button';
            openGiftsBtn.addEventListener('click', () => switchSection('gifts'));
            row.appendChild(openGiftsBtn);
            banner.appendChild(row);
            container.appendChild(banner);
        }

        // Friend list
        const listPanel = el('section', 'px-panel friends-panel');
        const head = el('div', 'friends-panel-head');
        head.appendChild(el('h3', '', 'Friend List'));
        const q = searchQuery.trim().toLowerCase();
        const filtered = q
            ? friends.filter(f =>
                `${f.display_name || ''}#${f.tag_code || ''}`.toLowerCase().includes(q)
            )
            : friends;
        head.appendChild(el('span', 'friends-count', `${filtered.length} shown`));
        listPanel.appendChild(head);

        if (filtered.length === 0) {
            listPanel.appendChild(el(
                'p',
                'friends-empty',
                friends.length === 0
                    ? 'No friends yet. Share an invite code or redeem one from a friend.'
                    : 'No friends match your search.'
            ));
            if (friends.length === 0) {
                const cta = el('div', 'friends-actions-row');
                cta.style.marginTop = '10px';
                const goInvites = el('button', 'px-button primary', 'Go to Invites');
                goInvites.type = 'button';
                goInvites.addEventListener('click', () => switchSection('invites'));
                cta.appendChild(goInvites);
                listPanel.appendChild(cta);
            }
        } else {
            const list = el('div', 'friends-list');
            filtered.forEach(friend => {
                const fid = String(friend.user_id || '');
                const row = el('div', 'px-row friends-item');
                const main = el('div', 'friends-item-main');

                const nameWrap = el('div', 'friends-item-name');
                nameWrap.appendChild(document.createTextNode(friend.display_name || 'Friend'));
                nameWrap.appendChild(el('span', 'friends-item-tag', `#${friend.tag_code || '0000'}`));

                const meta = el('div', 'friends-item-meta');
                const streakDays = Number(friend.streak_days || 0);
                meta.appendChild(el('span', 'px-tag', streakDays > 0 ? `${streakDays}d streak` : 'No streak'));
                if (friend.is_hyper_friend) {
                    meta.appendChild(el('span', 'px-badge', 'Hyper Friend'));
                }
                main.append(nameWrap, meta);

                const actions = el('div', 'friends-item-actions');
                const alreadySent = sentIds.has(fid);
                const capReached = sentToday >= cap;
                const sendBtn = el(
                    'button',
                    alreadySent || capReached ? 'px-button' : 'px-button primary',
                    alreadySent ? 'Sent today' : 'Send gift'
                );
                sendBtn.type = 'button';
                sendBtn.disabled = busy || alreadySent || capReached;
                bindHelp(
                    sendBtn,
                    alreadySent
                        ? 'You already sent this friend a gift today.'
                        : capReached
                            ? `Daily send limit reached (${cap}/${cap} UTC day).`
                            : 'Send a daily gift to advance or keep your 24-hour streak.'
                );
                sendBtn.addEventListener('click', () => {
                    invokeBridge('sendGift', [fid], `Sending gift to ${friend.display_name}…`);
                });

                const isConfirming = confirmRemoveId === fid;
                const removeBtn = el('button', 'px-button', isConfirming ? 'Confirm remove' : 'Remove');
                removeBtn.type = 'button';
                removeBtn.disabled = busy;
                if (isConfirming) removeBtn.classList.add('friends-danger-text');
                bindHelp(
                    removeBtn,
                    isConfirming
                        ? 'Click again to remove this friendship.'
                        : 'Remove this friend from your list.'
                );
                removeBtn.addEventListener('click', () => {
                    if (confirmRemoveId !== fid) {
                        confirmRemoveId = fid;
                        render();
                        return;
                    }
                    confirmRemoveId = null;
                    invokeBridge('removeFriend', [fid], `Removing ${friend.display_name}…`);
                });

                actions.append(sendBtn, removeBtn);
                row.append(main, actions);
                list.appendChild(row);
            });
            listPanel.appendChild(list);
        }

        container.appendChild(listPanel);
    }

    function renderGiftsSection(container) {
        if (!model.registered) {
            renderOnboarding(container);
            return;
        }
        const state = model.state || {};
        const gifts = state.unclaimed_gifts || [];
        const hyperCount = Number(state.unclaimed_hyper_rewards || 0);
        const rewardLog = model.reward_log || [];

        if (hyperCount > 0) {
            const hyperPanel = el('section', 'px-panel friends-panel');
            const head = el('div', 'friends-panel-head');
            head.appendChild(el('h3', '', 'Hyper-Friend Rewards'));
            head.appendChild(el('span', 'px-badge', `${hyperCount} ready`));
            hyperPanel.appendChild(head);
            hyperPanel.appendChild(el(
                'p',
                'friends-muted',
                '100-day streak milestone reached! Claim to receive a Master Ball, 3× Rare Candy, and 2,500¥.'
            ));
            const row = el('div', 'friends-actions-row');
            row.style.marginTop = '12px';
            const claimHyperBtn = el('button', 'px-button primary', 'Claim Hyper Rewards');
            claimHyperBtn.type = 'button';
            claimHyperBtn.disabled = busy;
            claimHyperBtn.addEventListener('click', () => {
                invokeBridge('claimHyperRewards', [], 'Claiming Hyper-Friend rewards…');
            });
            row.appendChild(claimHyperBtn);
            hyperPanel.appendChild(row);
            container.appendChild(hyperPanel);
        }

        // Pending inbox
        const inboxPanel = el('section', 'px-panel friends-panel');
        const head = el('div', 'friends-panel-head');
        head.appendChild(el('h3', '', 'Pending Gifts'));
        const claimAllBtn = el(
            'button',
            gifts.length > 0 ? 'px-button primary' : 'px-button',
            gifts.length > 0 ? `Claim All (${gifts.length})` : 'Claim All'
        );
        claimAllBtn.type = 'button';
        claimAllBtn.disabled = busy || gifts.length === 0;
        bindHelp(claimAllBtn, 'Open every pending gift and advance your streaks.');
        claimAllBtn.addEventListener('click', () => {
            invokeBridge('claimGifts', [], 'Opening pending gifts…');
        });
        head.appendChild(claimAllBtn);
        inboxPanel.appendChild(head);

        if (gifts.length === 0) {
            inboxPanel.appendChild(el(
                'p',
                'friends-empty',
                'No unopened gifts right now. Click Refresh to check for new gifts.'
            ));
        } else {
            const list = el('div', 'friends-list');
            gifts.forEach(gift => {
                const row = el('div', 'px-row friends-item');
                const main = el('div', 'friends-item-main');
                main.appendChild(el('span', 'friends-item-name', `Gift from ${gift.sender_label || 'Friend'}`));
                const meta = el('div', 'friends-item-meta');
                if (gift.utc_day) meta.appendChild(el('span', 'px-tag', gift.utc_day));
                const left = formatHoursLeft(gift.streak_expires_at);
                if (left) meta.appendChild(el('span', 'px-tag', `Streak window: ${left}`));
                row.append(main, meta);
                list.appendChild(row);
            });
            inboxPanel.appendChild(list);
        }
        container.appendChild(inboxPanel);

        // Recent rewards log
        const logPanel = el('section', 'px-panel friends-panel');
        const logHead = el('div', 'friends-panel-head');
        logHead.appendChild(el('h3', '', 'Recent Gift Rewards'));
        logHead.appendChild(el('span', 'friends-count', `${rewardLog.length} recorded`));
        logPanel.appendChild(logHead);

        if (rewardLog.length === 0) {
            logPanel.appendChild(el('p', 'friends-empty', 'Claimed gift items and Pokédollars will appear here.'));
        } else {
            const list = el('div', 'friends-list');
            rewardLog.slice(0, 10).forEach(entry => {
                const row = el('div', 'px-row friends-item');
                const main = el('div', 'friends-item-main');
                main.appendChild(el('span', 'friends-item-name', entry.reward || 'Reward'));
                const meta = el('div', 'friends-item-meta');
                if (entry.kind === 'hyper_friend') {
                    meta.appendChild(el('span', 'px-badge', 'Hyper Friend'));
                } else if (entry.new_streak) {
                    meta.appendChild(el('span', 'px-tag', `${entry.new_streak}d streak`));
                }
                if (entry.claimed_at) {
                    meta.appendChild(el('span', 'friends-muted', formatShortTime(entry.claimed_at)));
                }
                row.append(main, meta);
                list.appendChild(row);
            });
            logPanel.appendChild(list);
        }
        container.appendChild(logPanel);
    }

    function renderInvitesSection(container) {
        if (!model.registered) {
            renderOnboarding(container);
            return;
        }
        const invites = model.active_invites || [];

        // Redeem invite
        const redeemPanel = el('section', 'px-panel friends-panel');
        const rHead = el('div', 'friends-panel-head');
        rHead.appendChild(el('h3', '', 'Redeem an Invite Code'));
        redeemPanel.appendChild(rHead);

        const form = el('form', 'friends-inline-form');
        const codeInput = el('input', 'px-field');
        codeInput.type = 'text';
        codeInput.maxLength = 16;
        codeInput.placeholder = '10-character code (e.g. K7M9P2X4Q8)';
        codeInput.setAttribute('aria-label', 'Friend invite code');
        bindHelp(codeInput, 'Paste a single-use invite code from a friend.');

        const redeemBtn = el('button', 'px-button primary', 'Add Friend');
        redeemBtn.type = 'submit';
        redeemBtn.disabled = busy;
        form.append(codeInput, redeemBtn);
        form.addEventListener('submit', event => {
            event.preventDefault();
            const code = codeInput.value.trim();
            if (!code) {
                showToast('Enter an invite code first.', true);
                return;
            }
            invokeBridge('redeemInvite', [code], 'Redeeming friend invite…');
        });
        redeemPanel.appendChild(form);
        container.appendChild(redeemPanel);

        // Create & list active invites
        const sharePanel = el('section', 'px-panel friends-panel');
        const sHead = el('div', 'friends-panel-head');
        sHead.appendChild(el('h3', '', 'Your Invite Codes'));
        const createBtn = el('button', 'px-button primary', 'Create 24h Invite');
        createBtn.type = 'button';
        createBtn.disabled = busy;
        bindHelp(createBtn, 'Creates a single-use 24-hour invite code (up to 5 active).');
        createBtn.addEventListener('click', () => {
            invokeBridge('createInvite', [], 'Creating invite code…');
        });
        sHead.appendChild(createBtn);
        sharePanel.appendChild(sHead);

        if (invites.length === 0) {
            sharePanel.appendChild(el(
                'p',
                'friends-empty',
                'No active invites stored on this device. Click Create 24h Invite to generate one.'
            ));
        } else {
            const list = el('div', 'friends-list');
            invites.forEach(inv => {
                const row = el('div', 'px-row friends-item');
                const main = el('div', 'friends-item-main');
                main.appendChild(el('span', 'friends-code-text', inv.invite_code));
                const left = formatHoursLeft(inv.expires_at);
                if (left) main.appendChild(el('span', 'px-tag', left));

                const actions = el('div', 'friends-item-actions');
                const copyBtn = el('button', 'px-button', 'Copy');
                copyBtn.type = 'button';
                copyBtn.addEventListener('click', () => {
                    invokeBridge('copyText', [inv.invite_code]);
                });
                actions.appendChild(copyBtn);
                row.append(main, actions);
                list.appendChild(row);
            });
            sharePanel.appendChild(list);
        }
        container.appendChild(sharePanel);
    }

    function renderConnectionSection(container) {
        const cfg = (model && model.config) || {};
        const account = (model && model.account) || {};
        const state = (model && model.state) || {};

        const connPanel = el('section', 'px-panel friends-panel');
        const head = el('div', 'friends-panel-head');
        head.appendChild(el('h3', '', 'Backend Connection'));
        connPanel.appendChild(head);

        const form = el('form', 'friends-form');

        const urlRow = el('div', 'friends-field-row');
        const urlLabel = el('label', '', 'Server URL');
        urlLabel.htmlFor = 'conn-url';
        const urlInput = el('input', 'px-field');
        urlInput.id = 'conn-url';
        urlInput.type = 'text';
        urlInput.value = cfg.api_url || 'http://127.0.0.1:8080';
        urlRow.append(urlLabel, urlInput);

        const hdrRow = el('div', 'friends-field-row');
        const hdrLabel = el('label', '', 'X-Ankimon-Client Header');
        hdrLabel.htmlFor = 'conn-header';
        const hdrInput = el('input', 'px-field');
        hdrInput.id = 'conn-header';
        hdrInput.type = 'text';
        hdrInput.value = cfg.client_header !== undefined ? cfg.client_header : 'dev-local';
        hdrRow.append(hdrLabel, hdrInput);

        const actions = el('div', 'friends-actions-row');
        const saveBtn = el('button', 'px-button primary', 'Save Connection');
        saveBtn.type = 'submit';
        saveBtn.disabled = busy;

        const localBtn = el('button', 'px-button', 'Use Local Dev');
        localBtn.type = 'button';
        localBtn.addEventListener('click', () => {
            urlInput.value = cfg.local_preset || 'http://127.0.0.1:8080';
            hdrInput.value = 'dev-local';
        });

        const prodBtn = el('button', 'px-button', 'Use Production');
        prodBtn.type = 'button';
        prodBtn.addEventListener('click', () => {
            urlInput.value = cfg.production_preset || 'https://ankimon-backend.nozomi-home.art';
        });

        actions.append(saveBtn, localBtn, prodBtn);
        form.append(urlRow, hdrRow, actions);
        form.addEventListener('submit', event => {
            event.preventDefault();
            invokeBridge('saveConnection', [urlInput.value, hdrInput.value]);
        });
        connPanel.appendChild(form);
        container.appendChild(connPanel);

        // Account details & local reset
        const accPanel = el('section', 'px-panel friends-panel');
        const aHead = el('div', 'friends-panel-head');
        aHead.appendChild(el('h3', '', 'Local Profile'));
        accPanel.appendChild(aHead);

        if (!model.registered) {
            accPanel.appendChild(el('p', 'friends-empty', 'Not registered on a Friends server yet.'));
        } else {
            const dl = el('dl', 'friends-meta-grid');
            const pairs = [
                ['Trainer Tag', account.full_tag || '—'],
                ['User ID', account.user_id || '—'],
                ['State Version', String(state.state_version || 0)],
                ['Cached ETag', state.etag || 'None'],
            ];
            pairs.forEach(([k, v]) => {
                const wrap = el('div');
                wrap.append(el('dt', '', k), el('dd', '', v));
                dl.appendChild(wrap);
            });
            accPanel.appendChild(dl);

            const resetRow = el('div', 'friends-actions-row');
            resetRow.style.marginTop = '16px';
            const resetBtn = el(
                'button',
                'px-button',
                confirmReset ? 'Confirm Reset Local Profile' : 'Reset Local Profile'
            );
            resetBtn.type = 'button';
            if (confirmReset) resetBtn.classList.add('friends-danger-text');
            bindHelp(
                resetBtn,
                'Clears the local Friends token and cache so you can register a new test profile.',
                'Does not affect your Pokémon, items, or Anki decks.'
            );
            resetBtn.addEventListener('click', () => {
                if (!confirmReset) {
                    confirmReset = true;
                    render();
                    return;
                }
                confirmReset = false;
                invokeBridge('resetLocalAccount', []);
            });
            resetRow.appendChild(resetBtn);
            accPanel.appendChild(resetRow);
        }
        container.appendChild(accPanel);
    }

    function render() {
        if (!model) return;
        buildSectionNav();

        const currentDef = SECTIONS.find(s => s.id === activeSection) || SECTIONS[0];
        titleEl.textContent = currentDef.label;
        searchWrap.classList.toggle('hidden', activeSection !== 'friends' || !model.registered);
        if (refreshBtn) {
            refreshBtn.disabled = busy || !model.registered;
            refreshBtn.textContent = busy ? 'Syncing…' : 'Refresh';
        }

        const stack = el('div', 'friends-stack');
        if (activeSection === 'friends') {
            renderFriendsSection(stack);
        } else if (activeSection === 'gifts') {
            renderGiftsSection(stack);
        } else if (activeSection === 'invites') {
            renderInvitesSection(stack);
        } else if (activeSection === 'connection') {
            renderConnectionSection(stack);
        }
        contentEl.replaceChildren(stack);
        setHelp(currentDef.help, model.registered ? `Server: ${(model.config || {}).api_url || ''}` : 'Only connects when you register or click Refresh.');
    }

    function applyData(data) {
        if (!data || typeof data !== 'object') return;
        model = data;
        setBusy(false);
        render();
        if (data.error) {
            showToast(data.error, true);
        } else if (data.message && data.action && data.action !== 'init') {
            showToast(data.message, false);
        }
    }

    window.initializeFriends = function (data) {
        applyData(data);
        // Fetch live updates only when the user actually opens the Friends screen.
        if (data && data.registered && bridge && typeof bridge.syncState === 'function') {
            invokeBridge('syncState', [false], 'Checking for friend updates…');
        }
    };

    window.onFriendsData = function (data) {
        applyData(data);
    };

    // Controls
    if (selectEl) {
        selectEl.addEventListener('change', () => switchSection(selectEl.value));
    }
    if (refreshBtn) {
        bindHelp(refreshBtn, 'Sync friends, streaks, and pending gifts now.', 'Uses ETag caching when nothing changed.');
        refreshBtn.addEventListener('click', () => {
            invokeBridge('syncState', [false], 'Syncing with Friends server…');
        });
    }
    if (searchInput) {
        searchInput.addEventListener('input', () => {
            searchQuery = searchInput.value;
            clearSearchBtn.classList.toggle('hidden', !searchQuery);
            if (activeSection === 'friends') render();
        });
    }
    if (clearSearchBtn) {
        clearSearchBtn.addEventListener('click', () => {
            searchQuery = '';
            searchInput.value = '';
            clearSearchBtn.classList.add('hidden');
            render();
        });
    }

    if (navEl) {
        navEl.addEventListener('keydown', event => {
            if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
            const buttons = Array.from(navEl.querySelectorAll('.px-nav'));
            const idx = buttons.indexOf(document.activeElement);
            if (idx < 0 || buttons.length === 0) return;
            event.preventDefault();
            const delta = event.key === 'ArrowDown' ? 1 : -1;
            const next = buttons[(idx + delta + buttons.length) % buttons.length];
            switchSection(next.dataset.section);
            const focused = navEl.querySelector(`.px-nav[data-section="${next.dataset.section}"]`);
            if (focused) focused.focus({preventScroll: true});
        });
    }

    document.addEventListener('keydown', event => {
        if (event.key === '/' && document.activeElement !== searchInput && activeSection === 'friends' && model && model.registered) {
            const tag = (document.activeElement && document.activeElement.tagName) || '';
            if (tag !== 'INPUT' && tag !== 'TEXTAREA') {
                event.preventDefault();
                searchInput.focus();
            }
        }
    });

    if (typeof qt !== 'undefined' && qt.webChannelTransport) {
        new QWebChannel(qt.webChannelTransport, channel => {
            bridge = channel.objects && channel.objects.friends;
            if (typeof window.wireNavSwitcher === 'function') {
                window.wireNavSwitcher(channel.objects && channel.objects.nav);
            }
            if (bridge && typeof bridge.getCachedState === 'function' && !model) {
                bridge.getCachedState(data => {
                    if (data && !model) applyData(data);
                });
            }
        });
    }
})();
