// Where a Pokémon's front sprite is. Load this before a page's own script, from a
// page that is one folder below the add-on's. sprite_functions.py has the same rules.

// Animations not named after our ids; same list as _GIF_NAMES there.
const GIF_NAMES = { 925: '925-four', 10257: '925', 10255: '982-threesegment' };

// The folder is '' or 'shiny/'.
function pokemonSprite(id, folder = '', animated = false) {
    // The sprites of Ankimon's own forms ship with it; the rest are downloaded.
    const root = id > 20000 ? '../addon_sprites/pokemon' : '../user_files/sprites';
    return animated
        ? `${root}/front_default_gif/${folder}${GIF_NAMES[id] || id}.gif`
        : `${root}/front_default/${folder}${id}.png`;
}

// The animation that belongs to the URL of a static sprite.
function animatedSprite(url) {
    return url.replace('/front_default/', '/front_default_gif/')
        .replace(/([^/]+)\.png$/, (_, name) => `${GIF_NAMES[name] || name}.gif`);
}
