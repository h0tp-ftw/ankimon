// The hidden menu for rare entrances, and the secret in it. mobile.js calls
// noteDiscovery when an entrance plays and showDiscovery when a battle is over.
const ENTRANCE_NAMES = {Ultra: 'Ultra Beast'};
const EFFECT_NAMES = {destructive: 'Destructive', more_lines: 'More lines'};

let _discovery = null;

function noteDiscovery(found) {
    if (found && (found.menu || found.diancie)) _discovery = found;
}

// Shows what the last entrance uncovered, once. True if there was something.
function showDiscovery() {
    if (!_discovery) return false;
    const found = _discovery;
    _discovery = null;
    const secret = found.diancie ? revealDiancie : () => {};
    if (found.menu) {
        byId('entrances-btn').hidden = false;
        openEntrances('You found a hidden menu!', secret);
    } else {
        secret();
    }
    return true;
}

function forgetDiscovery() {
    _discovery = null;
}

function openEntrances(text = 'What happens when a rare Pokémon appears.', then = () => {}) {
    byId('entrances-text').textContent = text;
    mobileBridge.getEntrances(({choices, effects, found}) => {
        byId('entrance-list').replaceChildren(
            make('h4', 'px-section', 'Effects'), ...effects.map(effectRow),
            make('h4', 'px-section', 'Pokémon'), ...choices.map(choice => entranceRow(choice, found)),
        );
        Menu.show(byId('entrances-modal'), () => byId('entrances-modal').close());
        then();
    });
}

// A row with a switch. `press` gets the new value, or stops the change with false.
function switchRow(label, on, press) {
    const row = make('div', 'px-row');
    const name = row.appendChild(make('button', 'px-name', label));
    name.type = 'button';
    const toggle = row.appendChild(make('button', 'px-switch'));
    toggle.type = 'button';
    toggle.setAttribute('role', 'switch');
    toggle.setAttribute('aria-label', label);
    toggle.appendChild(make('span'));
    const show = value => {
        toggle.setAttribute('aria-checked', value);
        toggle.firstElementChild.textContent = value ? 'On' : 'Off';
    };
    show(on);
    row.onclick = () => {
        const value = toggle.getAttribute('aria-checked') !== 'true';
        if (press(value, name, toggle) !== false) show(value);
    };
    return row;
}

function effectRow({effect, on}) {
    return switchRow(EFFECT_NAMES[effect] || effect, on, value => mobileBridge.setEntranceEffect(effect, value));
}

function entranceRow({kind, on, until}, found) {
    const label = kind === 'Diancie' && !found ? '???' : ENTRANCE_NAMES[kind] || kind;
    if (until) {
        const row = make('div', 'px-row');
        row.appendChild(make('button', 'px-name', label)).type = 'button';
        row.appendChild(make('span', 'note', `Ended at trainer level ${until}`));
        return row;
    }
    return switchRow(label, on, (value, name, toggle) => {
        // The first touch only finds it.
        if (name.textContent === '???') {
            name.textContent = kind;
            toggle.setAttribute('aria-label', kind);
            revealDiancie();
            return false;
        }
        mobileBridge.setEntrance(kind, value);
    });
}

function revealDiancie() {
    mobileBridge.findDiancie(() => {});
    setSprite(byId('secret-sprite'), '../user_files/sprites/front_default_gif/719.gif');
    // Sprites are downloaded separately, so the badge may not be there yet.
    const badge = byId('secret-badge');
    badge.hidden = false;
    badge.onerror = () => { badge.hidden = true; };
    badge.src = '../user_files/sprites/badges/60.png';
    Menu.show(byId('secret-modal'), () => byId('secret-modal').close());
}
