// The Item Wishlist pop-up. Python sends the content with
// window.showWishlistPopup() and the page answers through the `popup` bridge.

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

    // {theme, sprites, title, message, detail, items: [{name, image_url}], shop_button}
    window.showWishlistPopup = function (data) {
        document.documentElement.dataset.theme = data.theme;
        document.body.classList.toggle('ankimon-sprites-hidden', !data.sprites);
        byId('wishlist-heading').textContent = data.title;
        byId('wishlist-message').textContent = data.message;
        byId('wishlist-detail').textContent = data.detail || '';

        const pictures = byId('wishlist-pictures');
        const items = (data.items || []).slice(0, 4);
        pictures.classList.toggle('many', items.length > 1);
        pictures.replaceChildren(...items.filter(item => item.image_url).map(item => {
            const img = document.createElement('img');
            img.src = item.image_url;
            img.alt = '';
            // An item without a picture file is still named in the sentence.
            img.onerror = () => img.remove();
            return img;
        }));

        // With somewhere to go, that is the main action. Otherwise closing is.
        const shop = byId('wishlist-shop');
        const close_button = byId('wishlist-close');
        shop.hidden = !data.shop_button;
        close_button.classList.toggle('primary', !data.shop_button);
        close_button.textContent = data.shop_button ? 'Remind me later' : 'Close';
    };

    byId('wishlist-close').addEventListener('click', close);
    byId('wishlist-shop').addEventListener('click', () => bridge?.openShop());

    // The cursor appears when the player points, clicks or presses a key.
    // Until then, Escape and Enter still work.
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
            event.preventDefault();
            close();
        } else if ((event.key === 'Enter' || event.key === ' ') && event.target === document.body) {
            const primary = document.querySelector('.wishlist-actions .primary:not([hidden])');
            if (primary) {
                event.preventDefault();
                primary.click();
            }
        }
    });
})();
