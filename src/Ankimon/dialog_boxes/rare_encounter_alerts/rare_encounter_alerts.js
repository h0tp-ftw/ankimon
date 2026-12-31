// The Rare Encounter Alert pop-up. Python sends the content with
// window.showRareEncounterAlert() and the page answers through the `popup` bridge.

(function () {
    'use strict';

    const byId = id => document.getElementById(id);
    let bridge = null;

    // In Anki the channel is always there. A browser previewing the page has none.
    if (typeof qt !== 'undefined') {
        new QWebChannel(qt.webChannelTransport, channel => {
            bridge = channel.objects.popup;
        });
    }

    const close = () => bridge?.close();

    // What each alert group contributes to the line under the sentence, and
    // the order the sentence names them in: a new encounter leads, the
    // always-catch wishlist follows, then the tiers, with the forms that only
    // modify another name — and event starters — at the end. `np` is the name
    // phrase; `one` marks the ones an English "one" can stand for.
    const GROUP_ORDER = [
        'new', 'wishlist', 'mythical', 'legendary', 'paradox',
        'ultra', 'regional', 'mega', 'gmax', 'starter',
    ];
    const GROUP_WORDS = {
        new: {start: 'You have a new encounter'},
        wishlist: {start: "It's in your Always Catch Wishlist", mid: "it's in your Always Catch Wishlist"},
        mythical: {np: 'a Mythical'},
        legendary: {np: 'a Legendary'},
        paradox: {np: 'a Paradox'},
        ultra: {np: 'an Ultra Beast'},
        regional: {np: 'a regional form'},
        mega: {np: 'a Mega', one: true},
        gmax: {np: 'a Gigantamax', one: true},
        starter: {np: 'a Starter'},
    };

    // The line under the sentence, from the groups this Pokémon matches:
    // "It's a Legendary, and a Mega one!", "You have a new encounter, and a
    // Gigantamax one!", "It's in your Always Catch Wishlist, and it's a
    // Mythical!". The first group opens the sentence; a group right after an
    // opening sentence says what it is, the ones between stand alone, and the
    // last arrives with "and". An "a Mega one" needs a noun to fall back on —
    // the new encounter, or the Pokémon itself — so after the wishlist, which
    // has none, it is "and it's a Mythical" instead.
    function composeEncounterLine(groups) {
        const matched = GROUP_ORDER.filter(key => groups.includes(key));
        if (!matched.length) return '';
        const head = matched[0];
        const words = GROUP_WORDS[head];
        const np = key => GROUP_WORDS[key].np;
        const one = key => (GROUP_WORDS[key].one ? ' one' : '');
        const parts = [words.start ?? "It's " + np(head)];
        const rest = matched.slice(1);
        rest.forEach((key, index) => {
            const last = index === rest.length - 1;
            if (last) {
                if (GROUP_WORDS[key].mid) parts.push('and ' + GROUP_WORDS[key].mid);
                else if (head === 'wishlist') parts.push("and it's " + np(key));
                else parts.push('and ' + np(key) + one(key));
            } else if (index === 0 && words.start) {
                // Right after the opening sentence, say what it is; the
                // wishlist keeps its own words in a quieter voice.
                parts.push(GROUP_WORDS[key].mid ?? "it's " + np(key));
            } else {
                parts.push(np(key));
            }
        });
        return parts.join(', ') + '!';
    }
    window.composeEncounterLine = composeEncounterLine;

    // A new encounter deserves more than "rare": the sentence picks one of
    // these, with the Pokémon's name between the two halves.
    const NEW_ENCOUNTER_LINES = [
        ['Look! A cool wild ', ' appeared!'],
        ['Persistence pays off! A wild ', ' is in your sights!'],
    ];

    // {theme, sprites, title, name, shiny, new_encounter, groups, image_url}
    window.showRareEncounterAlert = function (data) {
        document.documentElement.dataset.theme = data.theme;
        document.body.classList.toggle('ankimon-sprites-hidden', !data.sprites);
        byId('encounter-heading').textContent = data.title;

        // One sentence, with a shiny name in its gold.
        const name = data.name || '';
        const named = document.createElement('span');
        named.textContent = name;
        if (data.shiny) named.className = 'px-shiny';
        let before, after;
        if (data.new_encounter) {
            [before, after] = NEW_ENCOUNTER_LINES[Math.floor(Math.random() * NEW_ENCOUNTER_LINES.length)];
        } else if (data.shiny) {
            before = 'A Shiny wild ';
            after = ' appeared!';
        } else {
            before = 'A rare wild ';
            after = ' appeared!';
        }
        byId('encounter-message').replaceChildren(
            document.createTextNode(before),
            named,
            document.createTextNode(after),
        );
        byId('encounter-detail').textContent = composeEncounterLine(data.groups || []);

        const picture = byId('encounter-picture');
        picture.replaceChildren();
        if (data.image_url) {
            const img = document.createElement('img');
            img.src = data.image_url;
            img.alt = '';
            // A Pokémon without a sprite file is still named in the sentence.
            img.onerror = () => img.remove();
            picture.append(img);
        }
    };

    byId('encounter-close').addEventListener('click', close);

    // The cursor appears when the player points, clicks or presses a key.
    // Until then, Escape and Enter still work.
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
            event.preventDefault();
            close();
        } else if ((event.key === 'Enter' || event.key === ' ') && event.target === document.body) {
            event.preventDefault();
            close();
        }
    });
})();
