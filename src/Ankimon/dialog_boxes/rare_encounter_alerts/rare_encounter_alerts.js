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

    // {theme, sprites, title, name, shiny, detail, image_url}
    window.showRareEncounterAlert = function (data) {
        document.documentElement.dataset.theme = data.theme;
        document.body.classList.toggle('ankimon-sprites-hidden', !data.sprites);
        byId('encounter-heading').textContent = data.title;

        // One sentence, with a shiny name in its gold.
        const name = data.name || '';
        const named = document.createElement('span');
        named.textContent = name;
        if (data.shiny) named.className = 'px-shiny';
        byId('encounter-message').replaceChildren(
            document.createTextNode(data.shiny ? 'A Shiny wild ' : 'A rare wild '),
            named,
            document.createTextNode(' appeared!'),
        );
        byId('encounter-detail').textContent = data.detail || '';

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
