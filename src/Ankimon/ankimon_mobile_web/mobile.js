// State machine: "loading" → "empty" | "pending"

// Escape HTML metacharacters before interpolating user-controlled strings
// (Pokemon nicknames) into innerHTML — prevents stored-XSS from malicious names.
function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
}

// --- Battle-text localization -------------------------------------------------
// The desktop battle already routes its narration through the Python Translator;
// this mobile view is a separate hand-rolled path, so it carries its own small
// string table. Placeholders: {enemy} {companion} {move} {xp} are substituted by
// the caller (names arrive pre-wrapped in <strong>). Only the languages we
// localize battle text for are listed; everything else falls back to English.
window.__ankimonLang = 'en';

const MOBILE_I18N = {
    en: {
        wild_appeared: 'Wild {enemy} appeared!',
        companion_lost: '{companion} fainted! Wild {enemy} won the battle.',
        enemy_vulnerable: 'Wild {enemy} is vulnerable! What will you do?',
        companion_used: '{companion} used {move}!',
        enemy_used: 'Wild {enemy} used {move}!',
        companion_recharging: '{companion} is recharging!',
        enemy_recharging: 'Wild {enemy} is recharging!',
        caught: 'You caught {enemy}! <span style="color: var(--accent-green)">Success!</span>',
        defeated: '{enemy} was defeated! {xp}',
        btn_catch: 'Catch',
        btn_defeat: 'Defeat',
        btn_continue: 'Continue',
        btn_next_battle: 'Next Battle ▶',
        btn_finish: 'Finish ✓',
    },
    jp: {
        wild_appeared: '野生の{enemy}が現れた！',
        companion_lost: '{companion}は倒れた！野生の{enemy}に敗れてしまった…',
        enemy_vulnerable: '野生の{enemy}は目を回している！どうする？',
        companion_used: '{companion}の{move}！',
        enemy_used: '野生の{enemy}の{move}！',
        companion_recharging: '{companion}は反動で動けない！',
        enemy_recharging: '野生の{enemy}は反動で動けない！',
        caught: 'やった！{enemy}を捕まえた！',
        defeated: '野生の{enemy}を倒した！ {xp}',
        btn_catch: '捕まえる',
        btn_defeat: 'たおす',
        btn_continue: 'つづける',
        btn_next_battle: 'つぎのバトル ▶',
        btn_finish: '完了 ✓',
    },
    sp: {
        wild_appeared: '¡Un {enemy} salvaje apareció!',
        companion_lost: '¡{companion} se debilitó! El {enemy} salvaje ganó el combate.',
        enemy_vulnerable: '¡El {enemy} salvaje está vulnerable! ¿Qué quieres hacer?',
        companion_used: '¡{companion} usó {move}!',
        enemy_used: '¡El {enemy} salvaje usó {move}!',
        companion_recharging: '¡{companion} está recargando!',
        enemy_recharging: '¡El {enemy} salvaje está recargando!',
        caught: '¡Atrapaste a {enemy}! <span style="color: var(--accent-green)">¡Bien hecho!</span>',
        defeated: '¡Derrotaste al {enemy} salvaje! {xp}',
        btn_catch: 'Atrapar',
        btn_defeat: 'Derrotar',
        btn_continue: 'Continuar',
        btn_next_battle: 'Siguiente combate ▶',
        btn_finish: 'Finalizar ✓',
    },
};
MOBILE_I18N.es_latam = MOBILE_I18N.sp;

function mt(key, vars) {
    const table = MOBILE_I18N[window.__ankimonLang] || MOBILE_I18N.en;
    let s = table[key] || MOBILE_I18N.en[key] || key;
    if (vars) {
        for (const k in vars) {
            s = s.split('{' + k + '}').join(vars[k]);
        }
    }
    return s;
}

// Pull the language out of whatever payload Python last pushed.
function absorbLang(payload) {
    if (payload && typeof payload.language === 'string' && payload.language) {
        window.__ankimonLang = payload.language;
    }
}

// Localize the static battle-action buttons (their labels are also reset
// dynamically mid-battle, but the resting state comes from the HTML).
function applyMobileBattleI18n() {
    const map = {
        'replay-catch-btn': 'btn_catch',
        'replay-defeat-btn': 'btn_defeat',
        'replay-next-btn': 'btn_next_battle',
    };
    for (const id in map) {
        const el = document.getElementById(id);
        if (el) el.textContent = mt(map[id]);
    }
}

function showConfirm(message, onConfirm, onCancel = null) {
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay';
    overlay.style.zIndex = '1000';

    const modal = document.createElement('div');
    modal.className = 'modal';
    modal.style.maxWidth = '400px';

    const head = document.createElement('div');
    head.className = 'modal-head';
    const title = document.createElement('h3');
    title.textContent = 'Confirmation';
    head.appendChild(title);

    const body = document.createElement('div');
    body.className = 'modal-body';
    body.style.padding = '18px';
    body.style.fontSize = '0.95rem';
    body.style.lineHeight = '1.4';
    body.style.color = 'var(--text-main)';
    body.innerHTML = message;

    const foot = document.createElement('div');
    foot.className = 'modal-foot';
    foot.style.gap = '10px';

    const cancelBtn = document.createElement('button');
    cancelBtn.className = 'btn btn-secondary';
    cancelBtn.textContent = 'Cancel';
    cancelBtn.onclick = function() {
        document.body.removeChild(overlay);
        if (onCancel) onCancel();
    };

    const confirmBtn = document.createElement('button');
    confirmBtn.className = 'btn btn-primary';
    confirmBtn.textContent = 'Confirm';
    confirmBtn.onclick = function() {
        document.body.removeChild(overlay);
        onConfirm();
    };

    foot.appendChild(cancelBtn);
    foot.appendChild(confirmBtn);

    modal.appendChild(head);
    modal.appendChild(body);
    modal.appendChild(foot);
    overlay.appendChild(modal);

    document.body.appendChild(overlay);
}

function showAlert(message, onOk = null) {
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay';
    overlay.style.zIndex = '1000';

    const modal = document.createElement('div');
    modal.className = 'modal';
    modal.style.maxWidth = '400px';

    const head = document.createElement('div');
    head.className = 'modal-head';
    const title = document.createElement('h3');
    title.textContent = 'Notification';
    head.appendChild(title);

    const body = document.createElement('div');
    body.className = 'modal-body';
    body.style.padding = '18px';
    body.style.fontSize = '0.95rem';
    body.style.lineHeight = '1.4';
    body.style.color = 'var(--text-main)';
    body.textContent = message;

    const foot = document.createElement('div');
    foot.className = 'modal-foot';

    const okBtn = document.createElement('button');
    okBtn.className = 'btn btn-primary';
    okBtn.textContent = 'OK';
    okBtn.onclick = function() {
        document.body.removeChild(overlay);
        if (onOk) onOk();
    };

    foot.appendChild(okBtn);

    modal.appendChild(head);
    modal.appendChild(body);
    modal.appendChild(foot);
    overlay.appendChild(modal);

    document.body.appendChild(overlay);
}


let mobileBridge = null;
let nav = null;
let _currentMobileStatus = null;
let _replayCompanionOverride = null;

new QWebChannel(qt.webChannelTransport, function(channel) {
    window.parentChannel = channel; // Expose to iframe picker
    mobileBridge = channel.objects.mobile;
    nav = channel.objects && channel.objects.nav;
    window.nav = nav;
    loadStatus();
    if (window.wireNavSwitcher) {
        window.wireNavSwitcher(nav);
    }
});

function loadStatus() {
    if (!mobileBridge) return;
    mobileBridge.getMobileStatus(function(status) {
        render(status);
    });
}

function refreshStatus() {
    const icons = document.querySelectorAll('.spin-icon');
    icons.forEach(icon => icon.classList.add('spinning'));
    if (!mobileBridge) {
        setTimeout(() => icons.forEach(icon => icon.classList.remove('spinning')), 500);
        return;
    }
    mobileBridge.triggerAnkiSync(function(res) {
        if (!res.success) showAlert(res.error);
        mobileBridge.getMobileStatus(function(status) {
            render(status);
            setTimeout(() => icons.forEach(icon => icon.classList.remove('spinning')), 600);
        });
    });
}

function renderHandoff(status) {
    const panel = document.getElementById('mobile-handoff');
    if (!panel) return;
    const undo = document.getElementById('undo-mobile');
    const compare = document.getElementById('compare-mobile');
    const action = status.undo;
    panel.hidden = !(status.hold || status.paired || action);
    panel.classList.toggle('waiting', Boolean(status.hold));
    compare.hidden = !status.compare;
    compare.onclick = () => mobileBridge.compareMobileSaves();
    document.querySelectorAll('.actions-box button').forEach(btn => {
        btn.disabled = Boolean(status.hold);
    });
    undo.hidden = !action || Boolean(status.hold);
    if (panel.hidden) return;

    let title = 'Shared game ready';
    let detail = 'Resolve reviews on either computer. Let sync finish before switching.';
    if (status.hold) {
        title = 'Mobile rewards paused';
        detail = status.hold;
    } else if (action) {
        const verb = action.kind === 'dismiss' ? 'Dismissed' : 'Resolved';
        title = `${verb} ${action.reviews} mobile review${action.reviews === 1 ? '' : 's'}`;
        detail = status.paired
            ? 'Undo is available while rewards are unchanged. Sync before switching computers.'
            : 'Undo returns these reviews to the queue if their rewards are unchanged.';
        undo.disabled = false;
        undo.onclick = () => {
            undo.disabled = true;
            mobileBridge.undoMobileAction(action.id, result => {
                undo.disabled = false;
                if (result.error) showAlert(result.error);
                if (!result.cancelled) loadStatus();
            });
        };
    }
    document.getElementById('handoff-title').textContent = title;
    document.getElementById('handoff-detail').textContent = detail;
}

window.initializeMobile = function(status) {
    render(status);
};

window.liveRefreshMobile = function(status) {
    render(status);
};

window.updateMobileEstimates = function(estimates) {
    if (estimates.error) {
        const loader = document.getElementById('estimates-loader');
        loader.querySelector('img').hidden = true;
        loader.querySelector('span').textContent = 'Preview unavailable. Your reviews are still pending.';
        loader.classList.remove('hidden');
        return;
    }
    if (_currentMobileStatus) {
        _currentMobileStatus.estimates = estimates;
        _currentMobileStatus.estimates_loading = false;
        _currentMobileStatus.battle_count = estimates.encounters;
        
        // Update top badge count display with correct battle count
        const countDisplay = document.getElementById('top-count-display');
        if (countDisplay && _currentMobileStatus.pending_count > 0) {
            countDisplay.textContent = `${_currentMobileStatus.pending_count} / ${_currentMobileStatus.cap || 10000}`;
            countDisplay.classList.remove('hidden');
        }
    }

    const estXp = document.getElementById('est-xp');
    if (estXp) estXp.textContent = `+${estimates.xp || 0}`;
    const estEncounters = document.getElementById('est-encounters');
    if (estEncounters) estEncounters.textContent = estimates.encounters || 0;
    const estCatches = document.getElementById('est-catches');
    if (estCatches) estCatches.textContent = estimates.catches || 0;
    const estCashEl = document.getElementById('est-cash');
    if (estCashEl) {
        estCashEl.textContent = `+${estimates.cash || 0}`;
    }

    const caughtListContainer = document.getElementById('caught-list-container');
    const caughtListEl = document.getElementById('caught-list');

    if (caughtListEl) {
        caughtListEl.innerHTML = '';
        if (caughtListContainer) {
            const existingNote = caughtListContainer.querySelector('.truncation-note');
            if (existingNote) {
                existingNote.remove();
            }
        }
        const caughtList = estimates.caught_list || [];
        if (caughtList.length > 0) {
            if (caughtListContainer) caughtListContainer.style.display = 'block';
            caughtList.forEach(pkmn => {
                const item = document.createElement('div');
                item.className = 'caught-pokemon-item';
                const shinyIcon = pkmn.shiny ? '<span class="shiny-badge">✨</span> ' : '';
                item.innerHTML = `
                    <span class="caught-pokemon-name">${shinyIcon}${escapeHtml(pkmn.name)}</span>
                    <span class="caught-pokemon-lvl">Lv.${pkmn.level}</span>
                `;
                caughtListEl.appendChild(item);
            });
        } else {
            if (caughtListContainer) caughtListContainer.style.display = 'block';
            caughtListEl.innerHTML = `
                <div style="font-size: 12px; color: var(--text-muted); font-style: italic; padding: 4px 0;">
                    No Pokémon will be caught.
                </div>
            `;
        }

        if (estimates.is_truncated && caughtListContainer) {
            const noteEl = document.createElement('div');
            noteEl.className = 'truncation-note';
            noteEl.innerHTML = `
  ⚠ Preview shows first ${estimates.simulated_reviews} of ${estimates.total_reviews} reviews.
  XP and encounter counts include estimates for the remainder.
            `.trim();
            caughtListContainer.appendChild(noteEl);
        }
    }

    const loaderEl = document.getElementById('estimates-loader');
    if (loaderEl) {
        loaderEl.classList.add('hidden');
    }
};

window.onResolveNextReady = function(result) {
    absorbLang(result);
    if (!_replayRunning) return;
    if (result.done) {
        _replayRunning = false;
        loadStatus();
        return;
    }
    if (result.error) {
        _replayRunning = false;
        showAlert('Replay error: ' + result.error);
        loadStatus();
        return;
    }
    renderReplayBattle(result);
};


function render(status) {
    absorbLang(status);
    applyMobileBattleI18n();
    _currentMobileStatus = status;
    const loadingEl = document.getElementById('loading');
    if (loadingEl) {
        loadingEl.style.display = 'none';
    }

    const countDisplay = document.getElementById('top-count-display');
    if (countDisplay) {
        if (status.pending_count > 0) {
            countDisplay.textContent = `${status.pending_count} / ${status.cap || 10000}`;
            countDisplay.classList.remove('hidden');
        } else {
            countDisplay.classList.add('hidden');
        }
    }

    if (status.error) {
        renderHandoff({hold: status.error});
        return;
    }
    renderHandoff(status);

    if (_replayRunning) {
        return;
    }

    if (status.pending_count === 0) {
        showState('empty');
    } else {
        showState('pending', status);
    }
}

function showState(name, data) {
    document.querySelectorAll('#state-empty, #state-pending, #state-summary, #state-replay')
            .forEach(el => el.classList.remove('active'));
    const el = document.getElementById(`state-${name}`);
    if (el) {
        el.classList.add('active');
        if (name === 'pending' && data) fillPending(data);
    }
    
    // Toggle in-replay class on body for conditional styling
    document.body.classList.toggle('in-replay', name === 'replay');
}

function fillPending(data) {
    // Count / cap
    const countEl = document.getElementById('count-display') || document.getElementById('top-count-display');
    if (countEl) {
        countEl.textContent = `${data.pending_count} / ${data.cap}`;
    }

    // Ease breakdown
    const eb = data.ease_breakdown || {};
    const easeAgain = document.getElementById('ease-again');
    if (easeAgain) easeAgain.textContent = eb["1"] || 0;
    const easeHard = document.getElementById('ease-hard');
    if (easeHard) easeHard.textContent = eb["2"] || 0;
    const easeGood = document.getElementById('ease-good');
    if (easeGood) easeGood.textContent = eb["3"] || 0;
    const easeEasy = document.getElementById('ease-easy');
    if (easeEasy) easeEasy.textContent = eb["4"] || 0;

    // Show/hide estimates loader
    const loaderEl = document.getElementById('estimates-loader');
    if (loaderEl) {
        if (data.estimates_loading) {
            loaderEl.querySelector('img').hidden = false;
            loaderEl.querySelector('span').textContent = 'Calculating estimates...';
            loaderEl.classList.remove('hidden');
        } else {
            loaderEl.classList.add('hidden');
        }
    }

    // Auto-resolve preview
    const est = data.estimates || {};
    const estXp = document.getElementById('est-xp');
    if (estXp) estXp.textContent = `+${est.xp || 0}`;
    const estEncounters = document.getElementById('est-encounters');
    if (estEncounters) estEncounters.textContent = est.encounters || 0;
    const estCatches = document.getElementById('est-catches');
    if (estCatches) estCatches.textContent = est.catches || 0;
    const estCashEl = document.getElementById('est-cash');
    if (estCashEl) {
        estCashEl.textContent = `+${est.cash || 0}`;
    }

    const autoBattleStatus = document.getElementById('auto-battle-status');
    if (autoBattleStatus) {
        autoBattleStatus.textContent = data.auto_battle_mode || 'OFF';
    }

    const rareCatchEl = document.getElementById('rare-catch-status');
    if (rareCatchEl) {
        rareCatchEl.textContent = data.rare_catch_active ? 'ON' : 'OFF';
    }

    // Populate caught list
    const caughtListContainer = document.getElementById('caught-list-container');
    const caughtListEl = document.getElementById('caught-list');

    if (caughtListEl) {
        caughtListEl.innerHTML = '';
        if (caughtListContainer) {
            const existingNote = caughtListContainer.querySelector('.truncation-note');
            if (existingNote) {
                existingNote.remove();
            }
        }
        const caughtList = est.caught_list || [];
        if (caughtList.length > 0) {
            if (caughtListContainer) caughtListContainer.style.display = 'block';
            caughtList.forEach(pkmn => {
                const item = document.createElement('div');
                item.className = 'caught-pokemon-item';

                const shinyIcon = pkmn.shiny ? '<span class="shiny-badge">✨</span> ' : '';

                item.innerHTML = `
                    <span class="caught-pokemon-name">${shinyIcon}${escapeHtml(pkmn.name)}</span>
                    <span class="caught-pokemon-lvl">Lv.${pkmn.level}</span>
                `;
                caughtListEl.appendChild(item);
            });
        } else {
            if (caughtListContainer) caughtListContainer.style.display = 'block';
            caughtListEl.innerHTML = `
                <div style="font-size: 12px; color: var(--text-muted); font-style: italic; padding: 4px 0;">
                    No Pokémon will be caught.
                </div>
            `;
        }

        if (est.is_truncated && caughtListContainer) {
            const noteEl = document.createElement('div');
            noteEl.className = 'truncation-note';
            noteEl.innerHTML = `
  ⚠ Preview shows first ${est.simulated_reviews} of ${est.total_reviews} reviews.
  XP and encounter counts include estimates for the remainder.
            `.trim();
            caughtListContainer.appendChild(noteEl);
        }
    }



    // Render Team Grid
    const teamGrid = document.getElementById('team-grid');
    if (teamGrid && data.team_status && data.team_status.team) {
        teamGrid.innerHTML = '';
        data.team_status.team.forEach(member => {
            const card = document.createElement('div');
            card.className = 'team-card' + (member.inactive ? ' inactive' : '');
            card.setAttribute('data-id', member.individual_id);
            if (!data.hold) card.onclick = () => toggleMobileCompanion(member.individual_id);

            const memberName = escapeHtml(member.name);
            card.innerHTML = `
                <div class="team-sprite-wrap">
                    <img class="team-sprite" src="${escapeHtml(member.sprite_path)}" alt="${memberName}"
                         onerror="if (this.src.indexOf('_gif') !== -1) { this.src = this.src.replace('_gif', '').replace('.gif', '.png'); } else { this.onerror=null; this.src='../user_files/sprites/front_default/0.png'; }">
                </div>
                <div class="team-name"></div>
                <div class="team-level">Lv.${member.level}</div>
            `;
            setPokemonName(card.querySelector('.team-name'), member.name, member.shiny);
            teamGrid.appendChild(card);
        });
    }
}

function toggleMobileCompanion(individualId) {
    if (!mobileBridge) return;

    // Optimistic UI: toggle the active/inactive state immediately for instant feedback
    const cards = document.querySelectorAll('.team-card');
    cards.forEach(card => {
        if (card.getAttribute('data-id') === individualId) {
            card.classList.toggle('inactive');
        }
    });

    // Show the loader immediately
    const loaderEl = document.getElementById('estimates-loader');
    if (loaderEl) {
        loaderEl.classList.remove('hidden');
    }

    mobileBridge.toggleMobileCompanion(individualId, function(res) {
        if (res.success) {
            loadStatus();
        } else {
            showAlert('Error toggling companion: ' + res.error);
        }
    });
}



function dismissAll() {
    if (!mobileBridge) return;
    showConfirm('Dismiss all pending reviews without rewards? You can undo this until the next mobile action.', function() {
        mobileBridge.dismissAll(function(result) {
            if (result.success) {
                loadStatus();  // Re-render (will show State 1)
            } else {
                showAlert('Error: ' + result.error);
            }
        });
    });
}

function resolveAll() {
    if (!mobileBridge) return;
    const message = 'Resolve all pending battles? Ankimon will recalculate catches and XP using your current collection and settings. Results may differ from the preview.'
        + '<br/><br/><strong style="color: #ff5555; display: block; text-align: center;">⚠️ To avoid losing progress, wait until auto-resolve finishes before reviewing cards on desktop.</strong>';
    showConfirm(message, function() {
        const totalReviews = _currentMobileStatus ? _currentMobileStatus.pending_count : 0;
        runChunkedResolve(totalReviews);
    });
}

let _isResolvePaused = false;

function togglePauseResolve() {
    if (!mobileBridge) return;
    const btn = document.getElementById('resolve-pause-btn');
    if (_isResolvePaused) {
        mobileBridge.resumeBulkResolve(function() {
            _isResolvePaused = false;
            if (btn) btn.textContent = 'Pause';
            const headEl = document.querySelector('#resolve-progress-modal h3');
            if (headEl) headEl.textContent = 'Auto-Resolving Battles';
        });
    } else {
        mobileBridge.pauseBulkResolve(function() {
            _isResolvePaused = true;
            if (btn) btn.textContent = 'Resume';
            const headEl = document.querySelector('#resolve-progress-modal h3');
            if (headEl) headEl.textContent = 'Auto-Resolve Paused';
        });
    }
}

function stopResolve() {
    if (!mobileBridge) return;
    showConfirm('Stop auto-resolving? Any reviews processed so far will be saved.', function() {
        mobileBridge.stopBulkResolve(function() {
            // Background thread will exit, poller will pick up the completion.
        });
    });
}

function runChunkedResolve(totalReviews) {
    if (totalReviews <= 0) return;
    if (!mobileBridge) return;

    _isResolvePaused = false;
    const btn = document.getElementById('resolve-pause-btn');
    if (btn) btn.textContent = 'Pause';
    const headEl = document.querySelector('#resolve-progress-modal h3');
    if (headEl) headEl.textContent = 'Auto-Resolving Battles';

    const progressModal = document.getElementById('resolve-progress-modal');
    const textEl = document.getElementById('resolve-progress-text');
    const encountersEl = document.getElementById('resolve-progress-encounters');
    const barEl = document.getElementById('resolve-progress-bar-fill');

    if (progressModal) {
        progressModal.classList.remove('hidden');
    }
    
    function updateProgress(proc, total, encs) {
        if (textEl) {
            textEl.textContent = `Processed reviews: ${proc} / ${total} (${Math.round(proc * 100 / (total || 1))}%);`;
        }
        if (encountersEl) {
            encountersEl.textContent = `Encounters resolved: ${encs}`;
        }
        if (barEl) {
            barEl.style.width = `${Math.min(100, Math.round(proc * 100 / (total || 1)))}%`;
        }
    }

    updateProgress(0, totalReviews, 0);

    // Start background thread execution
    mobileBridge.startBulkResolve(function() {
        // Poll for progress updates
        let poller = setInterval(function() {
            mobileBridge.getBulkResolveProgress(function(progress) {
                updateProgress(progress.processed, progress.total, progress.resolved);

                // Update pause state dynamically
                const btnVal = document.getElementById('resolve-pause-btn');
                const headVal = document.querySelector('#resolve-progress-modal h3');
                if (progress.paused) {
                    _isResolvePaused = true;
                    if (btnVal) btnVal.textContent = 'Resume';
                    if (headVal) headVal.textContent = 'Auto-Resolve Paused';
                } else {
                    _isResolvePaused = false;
                    if (btnVal) btnVal.textContent = 'Pause';
                    if (headVal) headVal.textContent = 'Auto-Resolving Battles';
                }

                if (progress.done) {
                    clearInterval(poller);
                    if (progressModal) progressModal.classList.add('hidden');
                    if (progress.error) {
                        showAlert("Error in bulk resolve:\n" + progress.error);
                    } else {
                        showSummaryModal(progress);
                    }
                    loadStatus();
                }
            });
        }, 150);
    });
}

function showSummaryModal(result) {
    // Fill summary data in modal
    document.getElementById('modal-summary-xp').textContent = `+${result.xp_gained || 0}`;
    document.getElementById('modal-summary-encounters').textContent = result.resolved || 0;
    document.getElementById('modal-summary-catches').textContent = result.catches || 0;
    document.getElementById('modal-summary-cash').textContent = `+${result.cash_gained || 0}¥`;
    document.getElementById('modal-summary-trainer-xp').textContent = `+${result.trainer_xp_gained || 0}`;

    // Populate caught list
    const listEl = document.getElementById('modal-summary-caught-list');
    listEl.innerHTML = '';
    const caught = result.caught_list || [];
    if (caught.length === 0) {
        listEl.innerHTML = '<div style="color:var(--text-muted); font-size: 13px; text-align: center; padding: 12px 0;">No Pokémon caught.</div>';
    } else {
        caught.forEach(p => {
            const item = document.createElement('div');
            item.className = 'caught-pokemon-item';
            const shiny = p.shiny ? '<span class="shiny-badge">✨</span> ' : '';
            const tier = (p.tier && p.tier !== 'Normal') ? `<span class="tier-badge">${p.tier}</span>` : '';
            item.innerHTML = `
                <span class="caught-pokemon-name">${shiny}${escapeHtml(p.name)} ${tier}</span>
                <div style="display: flex; align-items: center; gap: 6px;">
                    <span class="caught-pokemon-lvl">Lv.${p.level}</span>
                    <span class="caught-pokemon-cp">CP ${p.cp || 10}</span>
                </div>
            `;
            listEl.appendChild(item);
        });
    }

    // Show modal overlay
    const modal = document.getElementById('summary-modal');
    if (modal) {
        modal.classList.remove('hidden');
    }
}

function closeSummaryModal() {
    const modal = document.getElementById('summary-modal');
    if (modal) {
        modal.classList.add('hidden');
    }
    loadStatus();  // Re-render: will show State 1 (no more pending battles)
}

// ===== Replay State =====

let _replayRunning = false;
let _replayTotal = 0;
let _replayResolved = 0;
let _currentReplayResult = null;
let _replayTimeouts = [];
// The replay commit waiting for its result, as {id, handle(result)}.
let _replayCommit = null;
let _commitSequence = 0;

function clearReplayTimeouts() {
    _replayTimeouts.forEach(clearTimeout);
    _replayTimeouts = [];
}

// A battle is lost when the companion faints while the enemy is still standing.
// Mirrors mobile_sync's companion_fainted (comp_hp_after <= 0) resolution.
function replayCompanionFainted(result) {
    const turns = (result && result.turns) || [];
    if (turns.length === 0) return false;
    const last = turns[turns.length - 1];
    return last.comp_hp_pct <= 0 && last.enemy_hp_pct > 0;
}

function startReplay() {
    _replayCompanionOverride = null;
    if (!mobileBridge) return;
    _replayRunning = true;
    clearReplayTimeouts();
    // Get total count from current pending status before starting
    mobileBridge.getMobileStatus(function(status) {
        _currentMobileStatus = status;
        // The team may have changed since the previous replay session.
        document.getElementById('replay-team-selector').replaceChildren();
        _replayTotal = status.battle_count || 0;
        _replayResolved = 0;
        showState('replay');
        updateReplayCounter();
        // Kick off the first battle
        loadNextBattle();
    });
}

function loadNextBattle() {
    // The previous battle is settled; never commit it again from here on.
    _currentReplayResult = null;
    if (!mobileBridge || !_replayRunning) return;
    // Disable button while loading
    const btn = document.getElementById('replay-next-btn');
    if (btn) { btn.disabled = true; btn.textContent = 'Resolving…'; }

    const companionOverrideId = _replayCompanionOverride || "";
    _replayCompanionOverride = null;

    mobileBridge.resolveNext(companionOverrideId, function(result) {
        if (result && result.loading) {
            return;
        }
        if (result && result.busy) {
            // A battle is still being saved; ask again shortly.
            _replayCompanionOverride = companionOverrideId || null;
            _replayTimeouts.push(setTimeout(loadNextBattle, 250));
            return;
        }
        if (result.done) {
            // All done — show summary equivalent
            _replayRunning = false;
            loadStatus();  // will show State 1 (empty)
            return;
        }
        if (result.error) {
            _replayRunning = false;
            showAlert('Replay error: ' + result.error);
            loadStatus();
            return;
        }
        renderReplayBattle(result);
    });
}

function setPokemonName(label, name, shiny) {
    label.textContent = name;
    if (shiny) {
        const badge = document.createElement('span');
        badge.className = 'shiny-badge';
        badge.textContent = '✨';
        label.prepend(badge, ' ');
    }
}

function renderReplayBattle(result) {
    _currentReplayResult = result;
    clearReplayTimeouts();

    // Hide controls initially during animation sequence
    const nextBtn = document.getElementById('replay-next-btn');
    if (nextBtn) { nextBtn.classList.add('hidden'); nextBtn.disabled = true; }
    const choiceBox = document.getElementById('replay-choice-controls');
    if (choiceBox) { choiceBox.classList.add('hidden'); }

    // Update counter
    updateReplayCounter();

    // Reset HP bars and colors
    const enemyHpBar = document.getElementById('replay-enemy-hp');
    const playerHpBar = document.getElementById('replay-player-hp');
    if (enemyHpBar) {
        enemyHpBar.style.width = '100%';
        enemyHpBar.className = 'hp-bar-fill hp-green';
    }
    if (playerHpBar) {
        playerHpBar.style.width = '100%';
        playerHpBar.className = 'hp-bar-fill player-hp hp-blue';
    }

    // Reset sprites and names
    const enemySprite = document.getElementById('replay-enemy-sprite');
    enemySprite.src = result.enemy_sprite || `../user_files/sprites/front_default/${result.enemy_id}.png`;
    enemySprite.className = 'battle-sprite enemy-battle-sprite'; // remove caught/fainted fade classes

    const playerSprite = document.getElementById('replay-player-sprite');
    if (playerSprite) {
        if (result.companion_sprite) {
            playerSprite.src = result.companion_sprite;
        }
        playerSprite.className = 'battle-sprite player-battle-sprite'; // remove fainted-fade class
    }

    setPokemonName(
        document.getElementById('replay-enemy-name'), result.enemy_name || '???', result.enemy_shiny
    );
    document.getElementById('replay-enemy-level').textContent = `Lv.${result.enemy_level}`;

    setPokemonName(
        document.getElementById('replay-player-name'), result.companion_name || 'Companion', result.companion_shiny
    );
    document.getElementById('replay-player-level').textContent = `Lv.${result.companion_level}`;

    // Render the compact selector
    renderReplayTeamSelector(result.companion_id);

    // Tier badge
    const tierEl = document.getElementById('replay-enemy-tier');
    if (tierEl) {
        tierEl.textContent = (result.enemy_tier && result.enemy_tier !== 'Normal') ? result.enemy_tier : '';
        tierEl.style.display = (result.enemy_tier && result.enemy_tier !== 'Normal') ? 'inline' : 'none';
    }

    // Reset cards entry animations
    const enemyCard = document.querySelector('.enemy-side');
    const playerCard = document.querySelector('.player-side');
    enemyCard.classList.remove('slide-in', 'damaged');
    playerCard.classList.remove('slide-in', 'attack-dash');

    // Trigger slide-in entry path animations
    void enemyCard.offsetWidth; // Reflow to restart animations
    enemyCard.classList.add('slide-in');
    playerCard.classList.add('slide-in');

    // Setup catch flash
    const catchFlash = document.getElementById('replay-catch-flash');
    if (catchFlash) {
        catchFlash.classList.add('hidden');
    }

    // Set initial narration
    const narrateEl = document.getElementById('narration-text');
    if (narrateEl) {
        narrateEl.innerHTML = `<span class="narrate-encounter">${mt('wild_appeared', { enemy: `<strong>${escapeHtml(result.enemy_name)}</strong>` })}</span>`;
    }

    // Timeline sequence: animate turns list sequentially
    const turns = result.turns || [];

    function animateTurn(idx) {
        if (!_replayRunning) return;
        if (idx >= turns.length) {
            const catchBtn = document.getElementById('replay-catch-btn');
            const defeatBtn = document.getElementById('replay-defeat-btn');
            if (replayCompanionFainted(result)) {
                // Companion fainted while the enemy is still standing — the battle
                // was lost, so there is nothing to catch. Only allow acknowledging.
                if (choiceBox) {
                    choiceBox.classList.remove('hidden');
                    if (catchBtn) {
                        catchBtn.disabled = true;
                        catchBtn.classList.add('hidden');
                    }
                    if (defeatBtn) {
                        defeatBtn.disabled = false;
                        defeatBtn.textContent = mt('btn_continue');
                        defeatBtn.classList.remove('btn-danger');
                        defeatBtn.classList.add('btn-secondary');
                    }
                }
                if (narrateEl) {
                    narrateEl.innerHTML = mt('companion_lost', { companion: `<strong>${escapeHtml(result.companion_name)}</strong>`, enemy: `<strong>${escapeHtml(result.enemy_name)}</strong>` });
                }
                return;
            }
            // Battle finished, show choice controls
            if (choiceBox) {
                choiceBox.classList.remove('hidden');
                if (catchBtn) {
                    catchBtn.disabled = false;
                    catchBtn.classList.remove('hidden');
                }
                if (defeatBtn) {
                    defeatBtn.disabled = false;
                    defeatBtn.textContent = mt('btn_defeat');
                    defeatBtn.classList.remove('btn-secondary');
                    defeatBtn.classList.add('btn-danger');
                }
            }
            if (narrateEl) {
                narrateEl.innerHTML = mt('enemy_vulnerable', { enemy: `<strong>${escapeHtml(result.enemy_name)}</strong>` });
            }
            return;
        }

        const turn = turns[idx];
        const userRecharging = Boolean(turn.user_recharging) || !turn.user_attack;
        const enemyRecharging = Boolean(turn.enemy_recharging) || !turn.enemy_attack;
        
        // 1. Player Attack
        if (!userRecharging) {
            playerCard.classList.add('attack-dash');
        }
        if (narrateEl) {
            narrateEl.innerHTML = userRecharging
                ? mt('companion_recharging', { companion: `<strong>${escapeHtml(result.companion_name)}</strong>` })
                : mt('companion_used', { companion: `<strong>${escapeHtml(result.companion_name)}</strong>`, move: `<strong>${escapeHtml(turn.user_attack)}</strong>` });
        }

        const tPlayer = setTimeout(() => {
            playerCard.classList.remove('attack-dash');
            
            // Shake enemy and deplete enemy HP
            if (!userRecharging) {
                enemyCard.classList.add('damaged');
            }
            if (enemyHpBar) {
                enemyHpBar.style.width = `${turn.enemy_hp_pct}%`;
                if (turn.enemy_hp_pct < 20) {
                    enemyHpBar.className = 'hp-bar-fill hp-red';
                } else if (turn.enemy_hp_pct < 50) {
                    enemyHpBar.className = 'hp-bar-fill hp-yellow';
                } else {
                    enemyHpBar.className = 'hp-bar-fill hp-green';
                }
            }

            const tEnemyHurt = setTimeout(() => {
                enemyCard.classList.remove('damaged');

                // If enemy fainted, skip enemy turn and finish battle
                if (turn.enemy_hp_pct <= 0) {
                    animateTurn(idx + 1);
                    return;
                }

                // 2. Enemy Attack
                if (!enemyRecharging) {
                    enemyCard.classList.add('attack-dash');
                }
                if (narrateEl) {
                    narrateEl.innerHTML = enemyRecharging
                        ? mt('enemy_recharging', { enemy: `<strong>${escapeHtml(result.enemy_name)}</strong>` })
                        : mt('enemy_used', { enemy: `<strong>${escapeHtml(result.enemy_name)}</strong>`, move: `<strong>${escapeHtml(turn.enemy_attack)}</strong>` });
                }

                const tEnemyAttack = setTimeout(() => {
                    enemyCard.classList.remove('attack-dash');
                    if (!enemyRecharging) {
                        playerCard.classList.add('damaged');
                    }

                    if (playerHpBar) {
                        playerHpBar.style.width = `${turn.comp_hp_pct}%`;
                        if (turn.comp_hp_pct < 20) {
                            playerHpBar.className = 'hp-bar-fill player-hp hp-red';
                        } else if (turn.comp_hp_pct < 50) {
                            playerHpBar.className = 'hp-bar-fill player-hp hp-yellow';
                        } else {
                            playerHpBar.className = 'hp-bar-fill player-hp hp-blue';
                        }
                    }

                    const tPlayerHurt = setTimeout(() => {
                        playerCard.classList.remove('damaged');
                        animateTurn(idx + 1);
                    }, 240);
                    _replayTimeouts.push(tPlayerHurt);

                }, 240);
                _replayTimeouts.push(tEnemyAttack);

            }, 240);
            _replayTimeouts.push(tEnemyHurt);

        }, 240);
        _replayTimeouts.push(tPlayer);
    }

    const tStart = setTimeout(() => {
        animateTurn(0);
    }, 100);
    _replayTimeouts.push(tStart);

}

// The bridge pushes each commit's result here once the save has committed
// (or failed). It can arrive before commitReplayOutcome's own reply.
window.onReplayCommitted = function(requestId, res) {
    const commit = _replayCommit;
    if (!commit || commit.id !== requestId) return;
    _replayCommit = null;
    commit.handle(res || {});
};

function chooseOutcome(choice) {
    // One commit at a time: a second click while saving does nothing.
    if (!mobileBridge || !_replayRunning || !_currentReplayResult || _replayCommit) return;

    const catchBtn = document.getElementById('replay-catch-btn');
    const defeatBtn = document.getElementById('replay-defeat-btn');
    if (catchBtn) catchBtn.disabled = true;
    if (defeatBtn) defeatBtn.disabled = true;

    const battle = _currentReplayResult;
    const requestId = Date.now() + "-" + (++_commitSequence);
    _replayCommit = {
        id: requestId,
        handle: function(res) {
            // The player may have left this battle while it was being saved.
            if (!_replayRunning || _currentReplayResult !== battle) return;
            if (!res.success) {
                showAlert("Outcome error: " + (res.error || "unknown error"));
                if (res.stale) {
                    // Already saved, or the queue changed: start over from it.
                    pauseReplay();
                    return;
                }
                // Nothing was saved: let the player try again. A lost battle
                // still has nothing to catch.
                const lostBattle = replayCompanionFainted(battle);
                if (catchBtn) {
                    catchBtn.disabled = lostBattle;
                    catchBtn.classList.toggle('hidden', lostBattle);
                }
                if (defeatBtn) defeatBtn.disabled = false;
                return;
            }

            const choiceBox = document.getElementById('replay-choice-controls');
            if (choiceBox) {
                choiceBox.classList.add('hidden');
            }

            _replayResolved++;
            if (typeof res.cash_gained !== 'undefined') {
                battle.cash_gained = res.cash_gained;
            }
            animateResolution(res.outcome, res.xp_gained, res.remaining);
        },
    };

    mobileBridge.commitReplayOutcome(choice, requestId, function(res) {
        // {loading: true}: the result follows through onReplayCommitted.
        if (res && res.loading) return;
        window.onReplayCommitted(requestId, res);
    });
}

function animateResolution(outcome, xp_gained, remaining) {
    if (!_replayRunning || !_currentReplayResult) return;

    const result = _currentReplayResult;
    const enemySprite = document.getElementById('replay-enemy-sprite');
    const catchFlash = document.getElementById('replay-catch-flash');
    const narrateEl = document.getElementById('narration-text');
    const nextBtn = document.getElementById('replay-next-btn');

    if (outcome === 'caught') {
        if (narrateEl) {
            narrateEl.innerHTML = mt('caught', { enemy: `<strong>${escapeHtml(result.enemy_name)}</strong>` });
        }
        if (catchFlash) {
            catchFlash.classList.remove('hidden');
            setTimeout(() => catchFlash.classList.add('hidden'), 300);
        }
        enemySprite.classList.add('caught-fade');
    } else if (replayCompanionFainted(result)) {
        // The companion fainted — this encounter was lost, not a victory.
        if (narrateEl) {
            narrateEl.innerHTML = mt('companion_lost', { companion: `<strong>${escapeHtml(result.companion_name)}</strong>`, enemy: `<strong>${escapeHtml(result.enemy_name)}</strong>` });
        }
        const playerSprite = document.getElementById('replay-player-sprite');
        if (playerSprite) playerSprite.classList.add('fainted-fade');
    } else {
        if (narrateEl) {
            narrateEl.innerHTML = mt('defeated', {
                enemy: `<strong>${escapeHtml(result.enemy_name)}</strong>`,
                xp: `<span style="color: var(--accent-blue)">+${xp_gained} XP</span>`,
            }) + (result.cash_gained > 0 ? ` <span style="color: var(--accent-gold)">+${result.cash_gained}¥</span>` : '');
        }
        enemySprite.classList.add('fainted-fade');
    }

    if (nextBtn) {
        nextBtn.classList.remove('hidden');
        if (remaining === 0) {
            nextBtn.textContent = mt('btn_finish');
            nextBtn.onclick = function() { _replayRunning = false; loadStatus(); };
        } else {
            nextBtn.textContent = mt('btn_next_battle');
            nextBtn.onclick = nextReplayBattle;
        }
        nextBtn.disabled = false;
    }
}

function nextReplayBattle() {
    loadNextBattle();
}

function pauseReplay() {
    _replayRunning = false;
    // A paused battle is never committed; Replay previews it afresh.
    _currentReplayResult = null;
    clearReplayTimeouts();
    // Return to pending state (or empty if all resolved)
    loadStatus();
}

function updateReplayCounter() {
    const el = document.getElementById('replay-battle-counter');
    if (el && _currentReplayResult) {
        const cpr = (_currentMobileStatus && _currentMobileStatus.cards_per_round) || 2;
        const totalReviews = (_currentMobileStatus && _currentMobileStatus.pending_count_at_start) || (_replayTotal * cpr);
        const resolvedReviews = _replayResolved * cpr;
        const remainingReviews = Math.max(0, totalReviews - resolvedReviews);
        
        el.textContent = `(${remainingReviews} reviews remaining)`;
    }
}

function renderReplayTeamSelector(activeCompanionId) {
    const container = document.getElementById('replay-team-selector');
    if (!container) return;

    if (!_currentMobileStatus || !_currentMobileStatus.team_status || !_currentMobileStatus.team_status.team) {
        container.innerHTML = '';
        return;
    }

    const team = _currentMobileStatus.team_status.team;
    
    // Only build team selector DOM cards once
    if (container.children.length === 0) {
        team.forEach(member => {
            const card = document.createElement('div');
            card.className = 'replay-member-card';
            card.dataset.individualId = member.individual_id;
            if (member.inactive) {
                card.classList.add('inactive');
            }

            const memberName = escapeHtml(member.name);
            card.innerHTML = `
                <div class="replay-member-sprite-wrap">
                    <img class="replay-member-sprite" src="${escapeHtml(member.sprite_path)}" alt="${memberName}"
                         onerror="if (this.src.indexOf('_gif') !== -1) { this.src = this.src.replace('_gif', '').replace('.gif', '.png'); } else { this.onerror=null; this.src='../user_files/sprites/front_default/0.png'; }">
                </div>
                <div class="replay-member-name"></div>
            `;

            setPokemonName(card.querySelector('.replay-member-name'), member.name, member.shiny);
            card.onclick = function() {
                if (card.classList.contains('active-selected')) return;
                // Never swap the battle while its outcome is being saved.
                if (_replayCommit) return;

                // Re-simulate with new companion
                _replayCompanionOverride = member.individual_id;
                mobileBridge.resolveNext(member.individual_id, function(result) {
                    if (result && (result.loading || result.busy)) {
                        return;
                    }
                    if (result.error) {
                        showAlert('Replay error: ' + result.error);
                        return;
                    }
                    renderReplayBattle(result);
                });
            };

            container.appendChild(card);
        });
    }

    // Update active selections dynamically to avoid complete DOM re-creations
    const cards = container.querySelectorAll('.replay-member-card');
    cards.forEach(card => {
        const indId = card.dataset.individualId;
        const isSelected = _replayCompanionOverride
            ? (_replayCompanionOverride === indId)
            : (activeCompanionId === indId);

        if (isSelected) {
            card.classList.add('active-selected');
        } else {
            card.classList.remove('active-selected');
        }
    });
}

function formatTime(timestamp) {
    if (!timestamp) return "";
    const ts = Number(timestamp);
    if (isNaN(ts) || ts <= 0) return "";
    const diffMs = Date.now() - ts;
    const diffSecs = Math.floor(diffMs / 1000);
    const diffMins = Math.floor(diffSecs / 60);
    const diffHours = Math.floor(diffMins / 60);
    
    if (diffSecs < 60) return "Just now";
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    
    const d = new Date(ts);
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function goToMobileReviews() {
    // Already on Mobile Reviews tab
}

function goToHistory() {
    if (nav && typeof nav.openHistory === 'function') {
        nav.openHistory();
    }
}



