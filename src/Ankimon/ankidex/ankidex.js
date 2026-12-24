/**
 * Ankidex - Core Logic
 */

// State Management
const state = {
  allPokemon: [], // Raw data from pokedex.json
  speciesMap: {}, // actual_id -> species object
  fullSpeciesMap: {}, // actual_id -> all species objects
  i18n: {}, // localized text overlay for the current language (see initializeAnkidex)
  collection: {
    owned: new Set(),
    shinies: new Set(),
    seen: new Set(),
    encounterable: new Set(),
  },
  collectionHash: "",
  ui: {
    mode: "collection", // 'collection' or 'discovery' (the map)
    currentScope: "national", // 'national' or number for generation
    activeFilter: "all", // 'all', 'caught', 'seen', 'uncaught', 'shiny'
    selectedTypes: new Set(),
    searchQuery: "",
    sortMode: "id-asc",
    viewMode: "grid",
    spriteMode: "static", // 'static' or 'animated'
    selectedPokemonId: null,
    tabs: { collection: "about", discovery: "catch" }, // Open details tab in each mode
    fossilScene: "", // The fossil animation that played last (seals.js), and its day
    fossilDay: "",
    tabForOne: "", // Open for the chosen Pokémon only, until the player picks a tab
    typeColors: true, // Color the links on the map by type
  },
  visibleIds: [], // Currently filtered and sorted IDs
  totalSpecies: 0,
  evolutionNote: "", // Note from Python
  abilities: {}, // ability_id -> description
  flavor: {}, // species_id -> Ankidex entry
  prerequisites: {}, // target_id -> [required_ids]
  sources: { fossils: {}, changes: {}, events: new Set(), unavailable: new Set() }, // Never wild
  regionalData: {
    boosts: {},
    forms: {},
  },
  mapDirty: true, // The map needs drawing again
  isInitializing: false, // Guard against concurrent initializations
  today: "", // Anki's day, from Python
  sighting: null, // The rare sighting that is playing (sightings.js)
};

// Configuration
// The mascot is the starter in the dialogue box.
const GEN_RANGES = [
  { id: 1, name: "Gen I", start: 1, end: 151, mascot: 1 },
  { id: 2, name: "Gen II", start: 152, end: 251, mascot: 155 },
  { id: 3, name: "Gen III", start: 252, end: 386, mascot: 258 },
  { id: 4, name: "Gen IV", start: 387, end: 493, mascot: 393 },
  { id: 5, name: "Gen V", start: 494, end: 649, mascot: 495 },
  { id: 6, name: "Gen VI", start: 650, end: 721, mascot: 656 },
  { id: 7, name: "Gen VII", start: 722, end: 809, mascot: 722 },
  { id: 8, name: "Gen VIII", start: 810, end: 905, mascot: 810 },
  { id: 9, name: "Gen IX", start: 906, end: 1025, mascot: 906 },
];

const TYPES = [
  "Normal",
  "Fire",
  "Water",
  "Grass",
  "Electric",
  "Ice",
  "Fighting",
  "Poison",
  "Ground",
  "Flying",
  "Psychic",
  "Bug",
  "Rock",
  "Ghost",
  "Dragon",
  "Dark",
  "Steel",
  "Fairy",
];

// White is easier to read than black on these.
const DARK_TYPES = ["Fighting", "Poison", "Ghost", "Dragon", "Dark"];

// Pokémon in the dialogue box when the subject isn't one itself
const ROTOM = 479; // Lives in the Pokédex, so it explains the controls.
const DITTO = 132; // Can be any of them: All Pokémon.
const MEW = 151; // Starts the first chain on the Discovery Map.
const TYPE_POKEMON = {
  Normal: 133,
  Fire: 4,
  Water: 7,
  Grass: 1,
  Electric: 25,
  Ice: 471,
  Fighting: 447,
  Poison: 23,
  Ground: 27,
  Flying: 16,
  Psychic: 63,
  Bug: 10,
  Rock: 74,
  Ghost: 92,
  Dragon: 147,
  Dark: 197,
  Steel: 304,
  Fairy: 35,
};

const ALL_POKEMON = "All Pokémon";

const STATS = {
  hp: "HP",
  atk: "Attack",
  def: "Defense",
  spa: "Sp. Atk",
  spd: "Sp. Def",
  spe: "Speed",
};

// Clockwise from the top, as in the Pokémon PC
const CHART_ORDER = ["hp", "atk", "def", "spe", "spd", "spa"];

const SORTS = {
  "id-asc": "Lowest number",
  "id-desc": "Highest number",
  "name-asc": "Name A–Z",
  "name-desc": "Name Z–A",
  "stat-desc": "Highest stats",
};

// Index with getVisibilityState()
const STATUS = ["unseen", "seen", "caught"];

const byId = (id) => document.getElementById(id);

const escapeHtml = (text) =>
  String(text).replace(
    /[&<>"]/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c],
  );

const icon = (name, label, className = "") =>
  `<svg class="${className}" role="img" aria-label="${label}"><title>${label}</title><use href="#icon-${name}"/></svg>`;

// Entry point called from Python
window.initializeAnkidex = async function (data) {
  state.collection.owned = new Set(data.owned);
  state.collection.shinies = new Set(data.shinies);
  state.collection.seen = new Set(data.seen);
  state.collection.encounterable = new Set(data.encounterable || []);
  // Localized in-game text for the current language (empty for English).
  // { names:{id:str}, types:{English:str}, abilities:{slug:str},
  //   abilityDesc:{slug:str}, flavor:{speciesId:str} }
  state.i18n = data.i18n || {};
  if (state.allPokemon.length) {
    applyI18nToSpecies();
    Object.assign(state.flavor, state.i18n.flavor || {});
  }
  state.evolutionNote = data.evolutionNote || "";
  state.today = data.today || "";
  state.prerequisites = data.prerequisites || {};
  state.regionalData = data.regional_data || { boosts: {}, forms: {} };
  const { fossils = {}, changes = {}, events = [], unavailable = [] } =
    data.sources || {};
  state.sources = {
    fossils,
    changes,
    events: new Set(events),
    unavailable: new Set(unavailable),
  };
  // Apply Preferences
  if (data.prefs) {
    state.ui.viewMode = data.prefs.viewMode || "grid";
    state.ui.sortMode = data.prefs.sortMode || "id-asc";
    state.ui.spriteMode = data.prefs.spriteMode || "static";
    state.ui.countMissedMoveUses = !!data.prefs.countMissedMoveUses;
    state.ui.typeColors = data.prefs.typeColors !== false;
    // One that has played since the page opened isn't saved yet.
    state.ui.fossilScene = state.ui.fossilScene || data.prefs.fossilScene || "";
    state.ui.fossilDay = state.ui.fossilDay || data.prefs.fossilDay || "";
  }

  // Update collection hash to detect status changes
  const newHash = `${data.owned.length}-${data.seen.length}-${data.shinies.length}-${data.owned.slice(0, 10).join(",")}`;
  const collectionChanged = state.collectionHash !== newHash;
  state.collectionHash = newHash;

  // A concurrent push during the async first-load has now been applied above;
  // the in-flight initialization will render the latest collection when it
  // resumes, so skip re-entering the load/render path.
  if (state.isInitializing) {
    return;
  }
  state.isInitializing = true;

  if (state.allPokemon.length === 0) {
    await loadSpeciesData();
    await loadFlavorData();
    await loadAbilityData();
    drawHiddenWord();
    renderTypeMenu();
    byId("sort-menu").innerHTML = optionsHtml("sort", Object.entries(SORTS));
    setupEventListeners();
  }
  if (collectionChanged) state.mapDirty = true;

  renderDexNav();
  const chosen = state.speciesMap[state.ui.selectedPokemonId];
  const wasListed = chosen && state.visibleIds.includes(chosen.actual_id);
  applyFiltersAndRender(collectionChanged);
  // Its tile may show another form now, one that the player has just met.
  const newTile =
    wasListed &&
    !state.visibleIds.includes(chosen.actual_id) &&
    state.visibleIds.find(
      (id) =>
        state.speciesMap[id].species_id === chosen.species_id &&
        getVisibilityState(id) > getVisibilityState(chosen.actual_id),
    );
  if (state.ui.selectedPokemonId)
    selectPokemon(newTile || state.ui.selectedPokemonId);
  showHelp(null);
  state.isInitializing = false;
};

// Overlay the localized species name + a parallel localized type list onto each
// loaded Pokémon. The English `p.types` is left intact (type filters, --type-*
// colour vars and effectiveness all key on it); `p.typesLocal` is display only.
function applyI18nToSpecies() {
  const names = (state.i18n && state.i18n.names) || {};
  const types = (state.i18n && state.i18n.types) || {};
  state.allPokemon.forEach((p) => {
    if (p._enName === undefined) p._enName = p.name;
    // A missing form translation must retain its form designation. Applying
    // the translated base name to a Mega/Gmax would make distinct forms equal.
    p.name = names[p.actual_id] ||
      (p.actual_id === p.species_id ? names[p.species_id] : null) || p._enName;
    p.typesLocal = (Array.isArray(p.types) ? p.types : []).map(
      (t) => types[t] || t,
    );
  });
}

function localTypeLabel(p, t, i) {
  return (p && p.typesLocal && p.typesLocal[i]) || t;
}

// The games call every form of these by the species' name alone. pokedex_functions.py
// has the same list.
const ONE_NAME_SPECIES = new Set([
  "Burmy",
  "Wormadam",
  "Rotom",
  "Basculin",
  "Pumpkaboo",
  "Gourgeist",
  "Oricorio",
  "Lycanroc",
  "Minior",
  "Basculegion",
  "Squawkabilly",
  "Tatsugiri",
]);

const hasOneName = (name) =>
  ONE_NAME_SPECIES.has(name.split("-")[0]) && !name.includes("-Mega");

function formatLoreName(name) {
  if (!name || typeof name !== "string") return name;

  if (hasOneName(name)) return name.split("-")[0];

  if (name.includes("-Mega-X"))
    return "Mega " + name.replace("-Mega-X", "") + " X";
  if (name.includes("-Mega-Y"))
    return "Mega " + name.replace("-Mega-Y", "") + " Y";
  if (name.includes("-Mega-Z"))
    return "Mega " + name.replace("-Mega-Z", "") + " Z";

  const replacements = {
    "-Mega": "Mega ",
    "-Gmax": "Gigantamax ",
    "-Alola": "Alolan ",
    "-Galar": "Galarian ",
    "-Paldea": "Paldean ",
    "-Hisui": "Hisuian ",
    "-Primal": "Primal ",
    "-Origin": "Origin ",
    "-Therian": "Therian ",
    "-Attack": "Attack ",
    "-Defense": "Defense ",
    "-Speed": "Speed ",
    "-Sky": "Sky ",
    "-Pirouette": "Pirouette ",
    "-Resolute": "Resolute ",
    "-Black": "Black ",
    "-White": "White ",
    "-Crowned": "Crowned ",
    "-Ice": "Ice Rider ",
    "-Shadow": "Shadow Rider ",
    "-Terastal": "Terastal ",
    "-Stellar": "Stellar ",
    "-Dusk-Mane": "Dusk Mane ",
    "-Dawn-Wings": "Dawn Wings ",
    "-Ultra": "Ultra ",
    "-Unbound": "Unbound ",
    "-Original": "Original Color ",
    "-Rapid-Strike": "Rapid Strike ",
    "-10%": "10% ",
    "-Complete": "Complete ",
  };

  for (const [suffix, prefix] of Object.entries(replacements)) {
    if (name.includes(suffix)) {
      return prefix + name.replace(suffix, "");
    }
  }

  return name;
}

function resolveActualId(id) {
  return id === 718 ? 10119 : id;
}

function getVisibilityState(id) {
  const actualId = resolveActualId(id);
  if (state.collection.owned.has(actualId)) return 2; // CAUGHT
  if (state.collection.seen.has(actualId)) return 1; // SEEN
  return 0; // NOT SEEN
}

async function loadAbilityData() {
  try {
    const response = await fetch("abilities.json");
    state.abilities = await response.json();
  } catch (err) {
    console.warn("Ability data not found.");
  }
}

async function loadFlavorData() {
  try {
    const response = await fetch("pokedex_flavor.json");
    state.flavor = await response.json();
    Object.assign(state.flavor, (state.i18n && state.i18n.flavor) || {});
  } catch (err) {
    console.warn("Flavor text not found, continuing without lore.");
  }
}

window.getAnkidexState = function () {
  return {
    viewMode: state.ui.viewMode,
    sortMode: state.ui.sortMode,
    spriteMode: state.ui.spriteMode,
    fossilScene: state.ui.fossilScene,
    fossilDay: state.ui.fossilDay,
  };
};

async function loadSpeciesData() {
  try {
    const response = await fetch("../data_files/pokedex.json");
    const rawData = await response.json();

    // Normalize and store
    const rawList = Object.values(rawData).filter((p) => p.species_id);

    const uniqueActual = new Map();
    const fullMap = {};
    rawList.forEach((p) => {
      const id = p.actual_id;

      // Prioritize base forms in fullMap (prevents forms like Arceus-Water from overwriting the base entry)
      const existing = fullMap[id];
      const isBase =
        !p.forme ||
        ["base", "normal", "land", "altered", "50%"].includes(
          p.forme.toLowerCase(),
        );
      if (!existing || isBase) {
        fullMap[id] = p;
      }

      // Map species_id to handle legendaries like Zygarde (718)
      // CRITICAL: Only do this for base forms to avoid overwriting (e.g. Mewtwo Mega Y overwriting Mewtwo)
      if (p.species_id && isBase) {
        fullMap[p.species_id] = p;
      }

      const existingUnique = uniqueActual.get(id);
      if (!existingUnique || isBase) {
        uniqueActual.set(id, p);
      }
    });
    state.allPokemon = Array.from(uniqueActual.values());
    state.fullSpeciesMap = fullMap;

    state.allPokemon.sort((a, b) => {
      if (a.species_id !== b.species_id) return a.species_id - b.species_id;
      const isBaseA =
        a.actual_id === a.species_id ||
        (a.forme && a.forme.toLowerCase() === "base");
      const isBaseB =
        b.actual_id === b.species_id ||
        (b.forme && b.forme.toLowerCase() === "base");
      if (isBaseA && !isBaseB) return -1;
      if (!isBaseA && isBaseB) return 1;
      return a.actual_id - b.actual_id;
    });

    state.allPokemon.forEach((p) => {
      state.speciesMap[p.actual_id] = p;
    });
    applyI18nToSpecies();

    state.totalSpecies = new Set(
      state.allPokemon.map((p) => p.species_id),
    ).size;
  } catch (err) {
    console.error("Failed to load species data:", err);
  }
}

function getDisplayId(p) {
  if (p.species_id === 718 && p.actual_id === 10119) return 718;
  const isBase =
    p.actual_id === p.species_id ||
    hasOneName(p._enName || p.name) ||
    !p.forme ||
    p.forme.toLowerCase() === "base";
  return isBase ? p.species_id : p.actual_id;
}

// Animations not named after our ids; same list as _GIF_NAMES in sprite_functions.py.
const GIF_NAMES = { 925: "925-four", 10257: "925", 10255: "982-threesegment" };

// The sprites of Ankimon's own forms ship with it; same rule as in sprite_functions.py.
const spriteRoot = (id) =>
  id > 20000 ? "../addon_sprites/pokemon" : "../user_files/sprites";

function getSpritePath(id, mode = state.ui.spriteMode) {
  // A player who owns the shiny sees it in place of the normal one.
  const folder = state.collection.shinies.has(Number(id)) ? "shiny/" : "";
  if (mode === "animated")
    return `${spriteRoot(id)}/front_default_gif/${folder}${GIF_NAMES[id] || id}.gif`;
  return `${spriteRoot(id)}/front_default/${folder}${id}.png`;
}

function handleSpriteError(img, id, speciesId) {
  if (img.src.endsWith(".gif")) {
    img.src = getSpritePath(id, "static");
    return;
  }
  if (img.src.includes("/shiny/")) {
    img.src = `${spriteRoot(id)}/front_default/${id}.png`;
    return;
  }
  if (id !== speciesId) {
    img.src = `../user_files/sprites/front_default/${speciesId}.png`;
    return;
  }
  if (!img.src.endsWith("/0.png"))
    img.src = "../user_files/sprites/front_default/0.png";
}

// Slowly shifting pixels in place of a word that the player hasn't earned yet. The
// length comes from the seed, so that it says nothing about the real word.
function hiddenHtml(seed, letters = 4 + (seed % 3)) {
  return `<i class="hidden-word" role="img" aria-label="Unknown" style="--letters: ${letters}; --shift: ${seed % 16}; animation-delay: -${(seed * 7) % 16}s"></i>`;
}

// Eight frames of scrambled letters, one above the other. Each letter is 5 × 7
// pixels with a gap of 1. Half of the pixels never change and the others change
// for a few frames, so that the word shimmers and doesn't flicker. It is a mask, and
// the stylesheet has the color.
function drawHiddenWord() {
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  canvas.width = 16 * 6;
  canvas.height = 8 * 7;
  const pick = (count) => Math.floor(Math.random() * count);
  const shade = () => [0, 0.18, 0.45, 0.9][pick(4)];
  for (let y = 0; y < 7; y++)
    for (let x = 0; x < canvas.width; x++) {
      if (x % 6 === 5) continue;
      const usual = shade();
      const other = pick(2) ? shade() : usual;
      const from = pick(8);
      for (let frame = 0; frame < 8; frame++) {
        context.globalAlpha = (frame - from + 8) % 8 < 3 ? other : usual;
        context.fillRect(x, y + frame * 7, 1, 1);
      }
    }
  document.documentElement.style.setProperty(
    "--hidden-word",
    `url(${canvas.toDataURL()})`,
  );
}

// In gold foil if the player owns this one as a shiny. Screen readers get the word.
function foilHtml(id, name) {
  return state.collection.shinies.has(id)
    ? `<span class="px-shiny"><span class="sr-only">Shiny </span>${escapeHtml(name)}</span>`
    : escapeHtml(name);
}

const loreNameHtml = (p) => foilHtml(p.actual_id, formatLoreName(p.name));

// The name, once the player has met it
function nameHtml(p, id = p.actual_id) {
  return getVisibilityState(id) >= 1 ? loreNameHtml(p) : hiddenHtml(id);
}

function displayNumber(p) {
  return `#${getDisplayId(p).toString().padStart(4, "0")}`;
}

// What keeps a Pokémon from being caught. seals.js draws it over the picture.
const SEAL_MARKS = {
  locked: ["lock", "Locked", "locked"],
  fossil: ["fossil", "Fossil", "fossil"],
};

function pictureHtml(p, mode, seal = "") {
  const id = p.actual_id;
  const canvas = seal
    ? `<canvas class="seal" width="96" height="96" data-seal="${seal}" data-of="${id}" aria-hidden="true"></canvas>`
    : "";
  return `<span class="picture"><img src="${getSpritePath(id, mode)}" data-sprite="${id}" data-species="${p.species_id}" alt="" loading="lazy">${canvas}</span>`;
}

// The ball on a progress bar gets better in even steps as the bar fills. The last
// one needs every Pokémon.
const BALLS = [
  "Poké",
  "Premier",
  "Heal",
  "Nest",
  "Net",
  "Safari",
  "Great",
  "Dive",
  "Repeat",
  "Quick",
  "Timer",
  "Dusk",
  "Ultra",
  "Luxury",
  "Master",
];
const LAST_BALL = BALLS.length - 1;

function ballLevel(done, total) {
  return total ? Math.floor((LAST_BALL * done) / total) : 0;
}

function ballSrc(done, total) {
  const name = BALLS[ballLevel(done, total)].toLowerCase().replace("é", "e");
  return `../user_files/sprites/items/${name}-ball.png`;
}

function nextBallText(done, total) {
  const next = ballLevel(done, total) + 1;
  if (next > LAST_BALL) return "You caught them all!";
  const more = Math.ceil((next * total) / LAST_BALL) - done;
  const article = next === LAST_BALL ? "the" : BALLS[next] === "Ultra" ? "an" : "a";
  return `${more} more for ${article} ${BALLS[next]} Ball.`;
}

function dexLinkHtml({ dex, name, mascot, help, detail = "", bar = "" }) {
  return `<button class="dex-link ${bar ? "gen" : "main"} px-nav" data-dex="${dex}" data-pokemon="${mascot}" data-help="${help}" data-detail="${detail}"><span class="name">${name}</span>${bar}</button>`;
}

function typesHtml(p) {
  return (Array.isArray(p.types) ? p.types : [])
    .map((type, i) => typeHtml(type, localTypeLabel(p, type, i)))
    .join("");
}

function typeHtml(type, label) {
  const light = DARK_TYPES.includes(type) ? " light" : "";
  return `<span class="px-type${light}" style="--type: var(--type-${type.toLowerCase()})">${escapeHtml(label)}</span>`;
}

// ============================================================
// SIDEBAR AND FILTERS
// ============================================================

function caughtSpeciesIn(start, end) {
  const caught = new Set();
  state.collection.owned.forEach((id) => {
    const p = state.speciesMap[id];
    if (p && p.species_id >= start && p.species_id <= end)
      caught.add(p.species_id);
  });
  return caught.size;
}

function renderDexNav() {
  const total = state.totalSpecies;
  const caught = caughtSpeciesIn(1, Infinity);
  const dexes = GEN_RANGES.map((gen) => {
    const inGen = new Set(
      state.allPokemon
        .map((p) => p.species_id)
        .filter((id) => id >= gen.start && id <= gen.end),
    ).size;
    return { ...gen, caught: caughtSpeciesIn(gen.start, gen.end), total: inGen };
  });

  byId("dex-nav").innerHTML = [
    {
      dex: "national",
      name: ALL_POKEMON,
      mascot: DITTO,
      help: "Every Pokémon, from Gen I to Gen IX.",
    },
    ...dexes.map(({ id, name, mascot, caught: done, total: all }) => ({
      dex: id,
      name,
      mascot,
      help: `${done}/${all} caught in ${name}.`,
      detail: nextBallText(done, all),
      bar: `<span class="count">${done}/${all}</span><span class="progress" style="--level: ${(100 * done) / (all || 1)}%"><i class="px-meter"></i><img src="${ballSrc(done, all)}" alt=""></span>`,
    })),
    {
      dex: "discovery",
      name: "Discovery Map",
      mascot: MEW,
      help: "See which Pokémon you need before a Legendary can appear.",
    },
  ]
    .map(dexLinkHtml)
    .join("");

  byId("dex-menu").innerHTML = optionsHtml("dex", [
    ["national", ALL_POKEMON],
    ...dexes.map((gen) => [gen.id, gen.name]),
    ["discovery", "Discovery Map"],
  ]);

  state.registry = { caught, total };
}

function showProgress(label, done, total, text) {
  const percent = total > 0 ? Math.round((done / total) * 100) : 0;
  byId("progress-label").textContent = label;
  byId("progress-percent").textContent = `${percent}%`;
  byId("progress-bar").style.setProperty("--level", `${percent}%`);
  byId("progress-ball").src = ballSrc(done, total);
  byId("progress-count").textContent = text;
}

function renderTypeMenu() {
  byId("type-menu").innerHTML = TYPES.map((type) => {
    const label = (state.i18n.types && state.i18n.types[type]) || type;
    return `<button class="type-choice px-tile px-switch" data-type="${type}" aria-pressed="false" data-pokemon="${TYPE_POKEMON[type]}" data-help="Show ${escapeHtml(label)} Pokémon.">${typeHtml(type, label)}</button>`;
  }).join("");
}

function optionsHtml(kind, options) {
  return options
    .map(
      ([value, label]) =>
        `<button role="option" data-${kind}="${value}">${label}</button>`,
    )
    .join("");
}

// Open one dropdown and close the others. Without a picker, close them all.
function openMenu(picker) {
  document.querySelectorAll(".picker").forEach((el) => {
    const isOpen = el === picker;
    el.querySelector(".picker-menu").classList.toggle("hidden", !isOpen);
    el.querySelector("[aria-haspopup]").setAttribute("aria-expanded", isOpen);
  });
  const choice = picker && picker.querySelector('[aria-selected="true"]');
  if (choice) choice.focus({ preventScroll: true });
}

function getOpenPicker() {
  const button = document.querySelector('.picker > [aria-expanded="true"]');
  return button && button.parentElement;
}

// Make every control match state.ui.
function syncControls() {
  const ui = state.ui;
  const dex = ui.mode === "discovery" ? "discovery" : String(ui.currentScope);
  const mark = (selector, isCurrent) =>
    document.querySelectorAll(selector).forEach((el) => {
      if (isCurrent(el)) el.setAttribute("aria-current", "true");
      else el.removeAttribute("aria-current");
    });
  const press = (selector, isPressed) =>
    document
      .querySelectorAll(selector)
      .forEach((el) => el.setAttribute("aria-pressed", isPressed(el)));

  document.body.classList.toggle("collection", ui.mode === "collection");
  document.body.classList.toggle("discovery", ui.mode === "discovery");
  document.body.classList.toggle("list", ui.viewMode === "list");
  document.body.classList.toggle("type-colors", ui.typeColors);

  mark(".dex-link", (el) => el.dataset.dex === dex);
  mark("#status-tabs .px-tab", (el) => el.dataset.filter === ui.activeFilter);
  mark("#det-tabs .px-tab", (el) => el.dataset.tab === getOpenTab());
  press(".view-button[data-view]", (el) => el.dataset.view === ui.viewMode);
  press(".type-choice", (el) => ui.selectedTypes.has(el.dataset.type));

  const animated = ui.spriteMode === "animated";
  const spriteToggle = byId("sprite-toggle");
  spriteToggle.setAttribute("aria-pressed", animated);
  spriteToggle.dataset.help = animated
    ? "Sprites move. Click to hold them still."
    : "Sprites stand still. Click to make them move.";

  const choose = (menu, isChosen) =>
    byId(menu)
      .querySelectorAll("button")
      .forEach((el) => el.setAttribute("aria-selected", isChosen(el)));
  choose("dex-menu", (el) => el.dataset.dex === dex);
  choose("sort-menu", (el) => el.dataset.sort === ui.sortMode);
  const title = byId("dex-menu").querySelector('[aria-selected="true"]');
  byId("page-title").textContent = title.textContent;
  byId("dex-button").textContent = title.textContent;
  const order = SORTS[ui.sortMode] || SORTS["id-asc"];
  byId("sort-button").textContent = order;
  byId("sort-button").setAttribute("aria-label", `Sort by: ${order}`);
  byId("clear-search").classList.toggle("hidden", !byId("pokemon-search").value);
  byId("type-swatches").innerHTML = [...ui.selectedTypes]
    .map((type) => `<i style="--type: var(--type-${type.toLowerCase()})"></i>`)
    .join("");
  byId("clear-filters").classList.toggle(
    "idle",
    ui.activeFilter === "all" &&
      ui.currentScope === "national" &&
      !ui.searchQuery &&
      !ui.selectedTypes.size,
  );
}

function clearFilters() {
  state.ui.searchQuery = "";
  state.ui.selectedTypes.clear();
  state.ui.activeFilter = "all";
  state.ui.currentScope = "national";
  byId("pokemon-search").value = "";
  applyFiltersAndRender();
}

function openDex(dex) {
  const mode = dex === "discovery" ? "discovery" : "collection";
  if (mode !== state.ui.mode) {
    state.ui.mode = mode;
    closeDetails();
  }
  if (mode === "collection")
    state.ui.currentScope = dex === "national" ? dex : parseInt(dex);
  applyFiltersAndRender();
  if (mode === "collection") byId("pokemon-grid").scrollTop = 0;
  showHelp(null);
}

// The list has one tile for each species: the first form with this status, if any is
// asked for. Forms that share one name count as a single Pokémon, which looks like one
// that the player has caught, or else seen.
function pickTiles(matches, status) {
  const stateOf = (p) => getVisibilityState(p.actual_id);
  const sharesTile = (p) => hasOneName(p._enName || p.name);
  const best = new Map();
  matches.filter(sharesTile).forEach((p) => {
    const other = best.get(p.species_id);
    if (!other || stateOf(p) > stateOf(other)) best.set(p.species_id, p);
  });
  const done = new Set();
  return matches.filter((p) => {
    if (done.has(p.species_id)) return false;
    if (sharesTile(p) && best.get(p.species_id) !== p) return false;
    if (status !== undefined && stateOf(p) !== status) return false;
    done.add(p.species_id);
    return true;
  });
}

function applyFiltersAndRender(forceAll = false) {
  const { currentScope, activeFilter, searchQuery, selectedTypes } = state.ui;
  const gen = GEN_RANGES.find((g) => g.id === currentScope);
  const matches = state.allPokemon.filter((p) => {
    if (gen && (p.species_id < gen.start || p.species_id > gen.end))
      return false;
    if (activeFilter === "shiny" && !state.collection.shinies.has(p.actual_id))
      return false;
    if (searchQuery) {
      const nameMatch = p.name.toLowerCase().includes(searchQuery);
      const number = searchQuery.replace(/^#?0*/, "");
      const numbers = [getDisplayId(p), p.actual_id].map(String);
      if (!nameMatch && !numbers.includes(number)) return false;
    }
    return !selectedTypes.size || p.types.some((t) => selectedTypes.has(t));
  });
  const status = { caught: 2, seen: 1, uncaught: 0 }[activeFilter];
  const filtered = pickTiles(matches, status);

  const statTotal = (p) =>
    Object.values(p.baseStats).reduce((sum, value) => sum + value, 0);
  const order = {
    "id-asc": (a, b) => getDisplayId(a) - getDisplayId(b),
    "id-desc": (a, b) => getDisplayId(b) - getDisplayId(a),
    "name-asc": (a, b) => a.name.localeCompare(b.name),
    "name-desc": (a, b) => b.name.localeCompare(a.name),
    "stat-desc": (a, b) => statTotal(b) - statTotal(a),
  }[state.ui.sortMode];
  if (order) filtered.sort(order);

  const newVisibleIds = filtered.map((p) => p.actual_id);
  const renderState = `${state.ui.spriteMode}-${state.ui.sortMode}`;
  const needsRender =
    forceAll ||
    newVisibleIds.join(",") !== state.visibleIds.join(",") ||
    state.lastRenderState !== renderState;
  state.visibleIds = newVisibleIds;
  state.lastRenderState = renderState;

  syncControls();
  if (needsRender) renderGrid();
  if (state.ui.mode === "discovery") {
    if (state.mapDirty) renderDiscoveryMap();
    else fitMap();
    showProgress(
      "Map completion",
      state.mapProgress.caught,
      state.mapProgress.total,
      `${state.mapProgress.caught}/${state.mapProgress.total} caught\n${state.mapProgress.chainsDone}/${state.mapProgress.chains} chains done`,
    );
  } else {
    const { caught, total } = state.registry;
    showProgress(
      "Total Progress",
      caught,
      total,
      `${caught}/${total} caught`,
    );
  }
}

// ============================================================
// LIST OF POKÉMON
// ============================================================

function tileHtml(p) {
  const id = p.actual_id;
  const visState = getVisibilityState(id);
  const seal = getSeal(p, id);
  const marks =
    (visState === 2 ? icon("ball", "Caught", "caught-mark") : "") +
    (seal ? icon(...SEAL_MARKS[seal]) : "");
  const current =
    id === state.ui.selectedPokemonId ? ` aria-current="true"` : "";
  return `<button class="dex-tile px-tile ${STATUS[visState]}" data-id="${id}" tabindex="-1"${current}><span class="number">${displayNumber(p)}</span><span class="marks">${marks}</span>${pictureHtml(p, undefined, seal)}<span class="name">${nameHtml(p)}</span><span class="types">${visState >= 1 ? typesHtml(p) : ""}</span></button>`;
}

function renderGrid() {
  const byNumber = state.ui.sortMode.startsWith("id-");
  const groups = [];
  state.visibleIds.forEach((id) => {
    const p = state.speciesMap[id];
    // Numbers are grouped by generation. Other orders are one long list.
    const gen =
      byNumber &&
      GEN_RANGES.find((g) => p.species_id >= g.start && p.species_id <= g.end);
    const name = gen ? gen.name : byNumber ? "Other" : "";
    let group = groups.find((g) => g.name === name);
    if (!group) groups.push((group = { name, tiles: [] }));
    group.tiles.push(tileHtml(p));
  });

  // The page of one generation has its name at the top already.
  const isWholeDex = state.ui.currentScope === "national";
  const grid = byId("pokemon-grid");
  grid.innerHTML = groups
    .map(
      ({ name, tiles }) =>
        `<div class="dex-group">${name ? `<h3>${isWholeDex ? name : ""}<span>${tiles.length} Pokémon</span></h3>` : ""}<div class="dex-tiles">${tiles.join("")}</div></div>`,
    )
    .join("");
  grid.classList.toggle("hidden", !groups.length);
  byId("empty-state").classList.toggle("hidden", groups.length > 0);
  drawSeals(grid);
  setTabStop(
    grid.querySelector(`[data-id="${state.ui.selectedPokemonId}"]`) ||
      grid.querySelector(".dex-tile"),
  );
}

// Tab reaches the list once. The arrow keys move inside it.
function setTabStop(tile) {
  document
    .querySelectorAll('.dex-tile[tabindex="0"]')
    .forEach((el) => el.setAttribute("tabindex", "-1"));
  if (tile) tile.setAttribute("tabindex", "0");
}

// ============================================================
// DETAILS OF THE CHOSEN POKÉMON
// ============================================================

function selectPokemon(id) {
  const p = state.fullSpeciesMap[id] || state.speciesMap[id];
  if (!p) {
    console.warn("Could not find data for Pokémon ID:", id);
    return;
  }
  const changed = state.ui.selectedPokemonId !== id;
  state.ui.selectedPokemonId = id;
  showDetails(true);
  markSelected();

  const visState = getVisibilityState(id);
  byId("det-id").textContent = displayNumber(p);
  byId("det-name").innerHTML = nameHtml(p, id);
  byId("det-types").innerHTML = visState >= 1 ? typesHtml(p) : "";

  const seal = getSeal(p, id);
  const [mark, label] = SEAL_MARKS[seal] || [];
  byId("det-seal").innerHTML = seal ? icon(mark, "") + label : "";
  const sealArt = byId("det-seal-art");
  Object.assign(sealArt.dataset, { seal, of: p.actual_id });
  if (changed) {
    // The way to get it comes first.
    state.ui.tabForOne = seal ? "catch" : "";
    playSeal(sealArt);
  } else if (!playing.has(sealArt)) restSeal(sealArt);

  byId("det-picture").className = `picture ${STATUS[visState]}`;
  const sprite = byId("det-sprite");
  sprite.dataset.sprite = p.actual_id;
  sprite.dataset.species = p.species_id;
  sprite.src = getSpritePath(p.actual_id);

  renderFacts(p, visState);
  renderAbilities(p, visState);
  renderStats(p, visState);
  renderEvolution(p);
  renderForms(p);
  renderCatch(p, id);
  showTab();
  if (changed) document.querySelector(".detail-body").scrollTop = 0;
}

// The panel takes its space from the list, so the list is laid out again. The
// Pokémon that the player is on stays at the same height.
function showDetails(isOpen) {
  if (document.body.classList.contains("details-open") === isOpen) return;
  const grid = byId("pokemon-grid");
  const anchor = getAnchor(isOpen);
  const top = anchor && anchor.getBoundingClientRect().top;
  const wasInList = document.activeElement.closest(".browser");
  document.body.classList.toggle("details-open", isOpen);
  if (wasInList && isListCovered()) byId("close-detail").focus({ preventScroll: true });
  restingPointer = lastPointer;
  if (anchor) grid.scrollTop += anchor.getBoundingClientRect().top - top;
  if (state.ui.mode !== "discovery") return;
  fitMap();
  const node = findTile(state.ui.selectedPokemonId);
  if (isOpen && node) node.scrollIntoView({ block: "nearest", inline: "nearest" });
}

// In a narrow window, the open details take the place of the list.
const isListCovered = () =>
  getComputedStyle(document.querySelector(".browser")).visibility === "hidden";

// The chosen tile, the one with the focus, or else one that is on the screen. The
// player may have moved on since choosing, so closing starts with the focus.
function getAnchor(isOpening) {
  const edges = byId("pokemon-grid").getBoundingClientRect();
  if (state.ui.mode === "discovery" || !edges.height) return null;
  const isIn = (el) => {
    if (!el || !el.matches(".dex-tile")) return false;
    const box = el.getBoundingClientRect();
    return box.bottom > edges.top && box.top < edges.bottom;
  };
  const middle = document.elementFromPoint(edges.left + 60, edges.top + edges.height / 2);
  const tiles = [document.activeElement, findTile(state.ui.selectedPokemonId)];
  if (isOpening) tiles.reverse();
  return [...tiles, middle && middle.closest(".dex-tile")].find(isIn);
}

function findTile(id) {
  const tile = state.ui.mode === "discovery" ? ".discovery-node" : ".dex-tile";
  return document.querySelector(`${tile}[data-id="${id}"]`);
}

function closeDetails() {
  showDetails(false);
  state.ui.selectedPokemonId = null;
  markSelected();
}

// Close them with the X or Escape. The focus goes back to the Pokémon, or to one on
// the screen if the player has scrolled away. Nothing scrolls.
function leaveDetails() {
  const id = state.ui.selectedPokemonId;
  const isInside = byId("detail-panel").contains(document.activeElement);
  const anchor = getAnchor(false);
  closeDetails();
  showHelp(null);
  const tile = anchor || findTile(id) || getStart();
  if (isInside && tile) tile.focus({ preventScroll: true });
}

function markSelected() {
  const id = String(state.ui.selectedPokemonId);
  document
    .querySelectorAll(".dex-tile[aria-current], .discovery-node[aria-current]")
    .forEach((el) => el.removeAttribute("aria-current"));
  document
    .querySelectorAll(
      `.dex-tile[data-id="${id}"], .discovery-node[data-id="${id}"]`,
    )
    .forEach((el) => {
      el.setAttribute("aria-current", "true");
      if (el.matches(".dex-tile")) setTabStop(el);
    });
  highlightChain(state.ui.selectedPokemonId);
}

const getOpenTab = () => state.ui.tabForOne || state.ui.tabs[state.ui.mode];

function showTab() {
  const tab = getOpenTab();
  document
    .querySelectorAll("[data-panel]")
    .forEach((el) => el.classList.toggle("hidden", el.dataset.panel !== tab));
  syncControls();
}

// Pixel art looks right at whole sizes only: twice as large, or as it is.
function fitSprite() {
  const sprite = byId("det-sprite");
  const box = byId("det-picture");
  const { naturalWidth: width, naturalHeight: height } = sprite;
  if (!width || !box.clientWidth) return;
  // Still sprites have an empty edge, so they may reach past the box.
  const spare = width === 96 ? 1.05 : 1;
  const scale =
    2 * height <= box.clientHeight * spare && 2 * width <= box.clientWidth
      ? 2
      : Math.min(1, box.clientHeight / height, box.clientWidth / width);
  sprite.style.width = `${width * scale}px`;
  byId("det-seal-art").style.width = `${96 * (box.clientHeight * 1.05 >= 192 ? 2 : 1)}px`;
}

function factsHtml(facts) {
  return facts
    .map(
      ([name, value]) =>
        `<div><dt>${name}</dt><dd>${value}</dd></div>`,
    )
    .join("");
}

function generationOf(p) {
  return GEN_RANGES.find(
    (g) => p.species_id >= g.start && p.species_id <= g.end,
  );
}

function renderFacts(p, visState) {
  const known = (value, seed) =>
    visState === 2 ? escapeHtml(value) : hiddenHtml(p.actual_id + seed, 3);
  const gen = generationOf(p);
  byId("det-facts").innerHTML = factsHtml([
    ["Height", known(`${p.heightm} m`, 1)],
    ["Weight", known(`${p.weightkg} kg`, 2)],
    ["Color", known(p.color || "Unknown", 3)],
    ["Introduced in", gen ? gen.name : "Unknown"],
  ]);
}

function renderAbilities(p, visState) {
  const container = byId("det-abilities");
  if (visState === 0) {
    container.innerHTML = factsHtml([[hiddenHtml(p.actual_id, 6), ""]]);
    return;
  }
  container.innerHTML = Object.entries(p.abilities || {})
    .map(([key, name]) => {
      const slug = name.toLowerCase().replace(/[^a-z0-9]/g, "");
      const label = (state.i18n.abilities && state.i18n.abilities[slug]) || name;
      const description =
        visState < 2
          ? "Catch this Pokémon to learn what its Ability does."
          : (state.i18n.abilityDesc && state.i18n.abilityDesc[slug]) ||
            state.abilities[slug] ||
            "Nobody has written down what this Ability does yet.";
      return `<div class="detail-row px-row" data-pokemon="${p.actual_id}" data-help="${escapeHtml(description)}"><button class="px-name">${escapeHtml(label)}</button>${key === "H" ? "<small>Hidden</small>" : ""}</div>`;
    })
    .join("");
}

// The chart from the Pokémon PC (RadarChart in pokemon_details.py), with the
// stats in the same places. It is as large as the panel allows.
function renderStats(p, visState) {
  const stats = p.baseStats || {};
  const known = visState === 2;
  const total = Object.values(stats).reduce((sum, value) => sum + value, 0);
  const body = document.querySelector(".detail-body");
  const width = body.clientWidth - 16;
  const height = Math.max(184, Math.min(width * 0.92, body.clientHeight - 32));
  const totalHtml = `Total<b>${known ? total : hiddenHtml(p.actual_id, 3)}</b>`;
  byId("det-stats").innerHTML = statChartHtml(
    stats,
    known,
    width,
    Math.floor(height),
    totalHtml,
  );
}

function statChartHtml(stats, known, width, height, totalHtml) {
  const [cx, cy] = [Math.round(width / 2), Math.round(height / 2)];
  const radius = Math.floor(Math.min(cy - 22, (cx - 58) / 0.866));
  // Few stats pass 150. A higher one makes the whole chart fit it.
  const max = Math.max(150, ...Object.values(stats));
  const corner = (i, r) => {
    const angle = ((i * 60 - 90) * Math.PI) / 180;
    return [cx + r * Math.cos(angle), cy + r * Math.sin(angle)].map(Math.round);
  };
  const hexagon = (size) =>
    CHART_ORDER.map((key, i) => corner(i, radius * size(key)).join()).join(" ");

  const rings = [0.25, 0.5, 0.75, 1]
    .map((size) => `<polygon class="ring" points="${hexagon(() => size)}"/>`)
    .join("");
  const spokes = CHART_ORDER.map((key, i) => {
    const [x, y] = corner(i, radius);
    return `<line class="ring" x1="${cx}" y1="${cy}" x2="${x}" y2="${y}"/>`;
  }).join("");
  const share = (key) => (stats[key] || 0) / max;
  const points = CHART_ORDER.map((key, i) => {
    const [x, y] = corner(i, radius * share(key));
    return `<rect x="${x - 3}" y="${y - 3}" width="6" height="6"/>`;
  }).join("");
  const labels = CHART_ORDER.map((key, i) => {
    const [x, y] = corner(i, radius);
    const value = known ? `<tspan class="value">${stats[key]}</tspan>` : "";
    if (i % 3 === 0)
      return `<text x="${cx}" y="${i ? y + 17 : y - 8}" text-anchor="middle">${STATS[key]} ${value}</text>`;
    const [side, anchor] = i < 3 ? [x + 9, "start"] : [x - 9, "end"];
    const below = value.replace("<tspan", `<tspan x="${side}" dy="17"`);
    return `<text x="${side}" y="${y + (known ? -3 : 4)}" text-anchor="${anchor}">${STATS[key]}${below}</text>`;
  }).join("");
  const shape = known ? `<polygon class="shape" points="${hexagon(share)}"/>${points}` : "";
  // The total is on the same line as the label at the top.
  return `<div class="chart-total" style="--line-y: ${cy - radius - 8}px">${totalHtml}</div><svg class="stat-chart" width="${width}" height="${height}" role="img" aria-label="Chart of the base stats">${rings}${spokes}${shape}${labels}</svg>`;
}

const plainName = (name) => name.toLowerCase().replace(/[^a-z0-9]/g, "");

// By its English name, as the evolutions have it
function findByName(name) {
  if (findByName.list !== state.allPokemon) {
    findByName.list = state.allPokemon;
    findByName.names = new Map();
    state.allPokemon.forEach((p) => {
      const key = plainName(p._enName || p.name);
      if (!findByName.names.has(key)) findByName.names.set(key, p);
    });
  }
  return findByName.names.get(plainName(name));
}

function getFirstForm(p) {
  const prevo = p.prevo && findByName(p.prevo);
  return prevo ? getFirstForm(prevo) : p;
}

function renderEvolution(p) {
  const evoContainer = document.getElementById("det-evo");
  evoContainer.innerHTML = "";
  const chain = [];
  const queue = [getFirstForm(p)];
  const visited = new Set();
  while (queue.length > 0) {
    const current = queue.shift();
    if (visited.has(current.actual_id)) continue;
    visited.add(current.actual_id);
    chain.push(current);
    if (current.evos)
      current.evos.forEach((evoName) => {
        const evo = findByName(evoName);
        if (evo) queue.push(evo);
      });
  }
  if (chain.length <= 1) {
    evoContainer.innerHTML = "<p>It doesn't evolve.</p>";
    return;
  }
  chain.forEach((node) => {
    const el = document.createElement("button");
    const visState = getVisibilityState(node.actual_id);
    el.className = `evo-node px-tile ${STATUS[visState]}`;
    el.dataset.id = node.actual_id;
    if (node.actual_id === state.ui.selectedPokemonId)
      el.setAttribute("aria-current", "true");
    let evoCondition = "";
    if (node.prevo) {
      let conds = [];
      if (node.evoLevel) {
        conds.push(`Lv ${node.evoLevel}`);
      }

      if (node.evoType) {
        switch (node.evoType) {
          case "levelFriendship":
            conds.push("Friendship");
            break;
          case "useItem":
            conds.push(node.evoItem || "Item");
            break;
          case "trade":
            conds.push(node.evoItem || "Trade");
            break;
          case "levelMove":
            if (node.evoMove && node.evoMoveUses > 0) {
              const unit = node.evoMoveUses === 1 ? "time" : "times";
              const verb = state.ui.countMissedMoveUses ? "Use" : "Land";
              conds.push(`${verb} ${node.evoMove} ${node.evoMoveUses} ${unit}`);
            } else {
              conds.push(node.evoMove || "Move");
            }
            break;
          case "levelHold":
            conds.push(node.evoItem ? `Hold ${node.evoItem}` : "Hold Item");
            break;
        }
      }

      if (node.evoHpLost > 0) {
        conds.push(`Lose ${node.evoHpLost} HP in one battle without fainting`);
      } else if (node.evoDefeated > 0) {
        conds.push(`Defeat ${node.evoDefeated} Pokémon`);
      } else if (node.evoCondition) {
        conds.push(`(${node.evoCondition})`);
      }

      const lines = [];
      if (node.evoRegion) {
        if (node.evoMoveUses > 0) lines.push(`Set Active Region to ${node.evoRegion}`);
        else conds.push(`in ${node.evoRegion}`);
      }

      lines.unshift(conds.join(" ") || "Special");
      evoCondition = lines
        .map((line) => `<span class="evo-condition">${escapeHtml(line)}</span>`)
        .join("");
    }
    el.innerHTML = `${pictureHtml(node)}<span class="evo-info"><span class="evo-name">${nameHtml(node)}</span>${evoCondition}</span>`;
    evoContainer.appendChild(el);
  });
}

function miniTileHtml(p, id, label, caption = "") {
  const current =
    id === state.ui.selectedPokemonId ? ` aria-current="true"` : "";
  return `<button class="mini-tile px-tile ${STATUS[getVisibilityState(id)]}" data-id="${id}"${current}>${pictureHtml(p, "static")}<span>${label}</span>${caption}</button>`;
}

function renderForms(p) {
  const forms = state.allPokemon.filter(
    (x) =>
      x.species_id === p.species_id &&
      (state.collection.encounterable.has(x.actual_id) ||
        state.collection.owned.has(x.actual_id) ||
        (x.forme &&
          ["Alola", "Galar", "Hisui", "Paldea"].some((r) =>
            x.forme.includes(r),
          ))),
  );
  byId("det-forms-section").classList.toggle("hidden", forms.length <= 1);
  byId("det-forms").innerHTML = forms
    .map((form) => {
      const isBase = !form.forme || form.forme.toLowerCase() === "base";
      const known = isBase || getVisibilityState(form.actual_id) >= 1;
      const label = known
        ? foilHtml(form.actual_id, form.forme || "Base")
        : hiddenHtml(form.actual_id);
      return miniTileHtml(form, form.actual_id, label);
    })
    .join("");
}

// ============================================================
// HOW TO CATCH IT
// ============================================================

const isOwned = (id) => state.collection.owned.has(resolveActualId(id));

function asRequirements(reqs) {
  if (!reqs) return { ids: [], any: false };
  if (Array.isArray(reqs) && reqs[0] === "OR") return { ids: reqs[1], any: true };
  return { ids: Array.isArray(reqs) ? reqs : [reqs], any: false };
}

// The game checks a form's own requirements first, then its species'
// (_meets_prerequisites in encounter_functions.py).
function getRequirements(p, id) {
  const forme = (p.forme || "").toLowerCase();
  const isMegaGmax = forme.includes("mega") || forme.includes("gmax");
  if (isMegaGmax && p.actual_id !== p.species_id)
    return { ids: [p.species_id], any: false };
  return asRequirements(
    state.prerequisites[id] || state.prerequisites[p.species_id],
  );
}

function getUnlocks(id) {
  return Object.entries(state.prerequisites)
    .filter(([, reqs]) => asRequirements(reqs).ids.includes(id))
    .map(([target]) => parseInt(target))
    .filter((target) => state.fullSpeciesMap[target]);
}

const capitalize = (word) => word[0].toUpperCase() + word.slice(1);

// The regions of a form that is never in the wild anywhere else
const onlyRegions = (id) => ((state.regionalData.only || {})[id] || []).map(capitalize);

function boostedRegions(p, id) {
  const gen = generationOf(p);
  const regions = [];
  if (state.regionalData.forms[id]) regions.push(state.regionalData.forms[id]);
  Object.entries(state.regionalData.boosts).forEach(([region, gens]) => {
    if (gen && gens.includes(gen.id) && !regions.includes(region))
      regions.push(region);
  });
  return regions.map(capitalize);
}

// "Uxie, Azelf and 1 more you haven't met", as HTML
function listNames(ids, lastWord = "and") {
  const names = [];
  let unknown = 0;
  ids.forEach((id) => {
    const p = state.fullSpeciesMap[id];
    if (p && getVisibilityState(id) >= 1) names.push(loreNameHtml(p));
    else unknown++;
  });
  if (unknown)
    names.push(
      names.length
        ? `${unknown} more you haven't met`
        : unknown === 1
          ? "a Pokémon you haven't met"
          : `${unknown} Pokémon you haven't met`,
    );
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} ${lastWord} ${names[names.length - 1]}`;
}

// How the player gets a Pokémon that is never in the wild, whatever the settings are:
// from a "fossil", at an "event", by "evolving" one they have had, by a "change" of
// form, or not "yet".
function getSource(p) {
  const { fossils, changes = {}, events, unavailable } = state.sources;
  const id = p.species_id;
  const change = changes[p.actual_id];
  if (change) return { kind: "change", ...change, prevo: state.speciesMap[id] };
  if (p.actual_id !== id || !(events.has(id) || unavailable.has(id))) return null;
  const prevo = p.prevo && findByName(p.prevo);
  if (prevo && isOwned(prevo.actual_id)) return { kind: "evolving", prevo };
  if (events.has(id)) return { kind: "event" };
  const fossil = fossils[getFirstForm(p).species_id];
  return fossil ? { kind: "fossil", ...fossil, prevo } : { kind: "yet" };
}

// "locked" or "fossil", for the picture and the mark of one that isn't caught
function getSeal(p, id) {
  if (isOwned(id)) return "";
  const { kind } = getSource(p) || {};
  if (kind === "fossil") return kind;
  const { isLocked } = getRequirementProgress(p, id);
  return isLocked || kind === "event" || kind === "yet" ? "locked" : "";
}

const itemName = (item) =>
  item.replace(/(^|-)(\w)/g, (_, dash, letter) => (dash && " ") + letter.toUpperCase());

function getSourceInfo({ kind, item, owned, other, prevo }) {
  if (kind === "evolving")
    return {
      status: "By evolving",
      text: `Evolve ${loreNameHtml(prevo)} to get it.`,
      detail: "",
    };
  if (kind === "change")
    return {
      status: "By changing form",
      text: `Use a ${itemName(item)} on a ${formatLoreName(prevo.name)} to get it.`,
      detail: owned ? "You have one in your Bag." : "Look for one in the Mart.",
    };
  if (kind === "event")
    return {
      status: "Events only",
      text: "It never appears in the wild.",
      detail: "Starters only come from events. The Ankimon Discord announces them.",
    };
  if (kind === "yet")
    return {
      status: "Not found yet",
      text: "It died out long ago, and nobody has found its fossil yet.",
      detail: "It can't be caught in this version of Ankimon.",
    };
  const name = itemName(item);
  if (other)
    return {
      status: "Fossil",
      text: `It died out long ago. Only a ${name} and a ${itemName(other.item)} together can bring it back.`,
      detail:
        owned && other.owned
          ? "You have both. Use one in your Bag."
          : owned || other.owned
            ? `You have the ${owned ? name : itemName(other.item)}. Look for the other in the Mart, or earn it while you review.`
            : "Look for them in the Mart, or earn them while you review.",
    };
  const an = /^[AEIOU]/.test(name) ? "an" : "a";
  return {
    status: "Fossil",
    text: prevo
      ? `It died out long ago. It evolves from a Pokémon that ${an} ${name} brings back.`
      : `It died out long ago. Only ${an} ${name} can bring it back.`,
    detail: owned
      ? `You have ${owned === 1 ? "one" : owned}. Use it in your Bag.`
      : "Look for one in the Mart, or earn one while you review.",
  };
}

// How many of its requirements the player has caught. The Catch tab and the lock in
// the list both use this, so they always agree.
function getRequirementProgress(p, id) {
  const { ids, any } = getRequirements(p, id);
  const missing = ids.filter((reqId) => !isOwned(reqId));
  const needed = any ? 1 : ids.length;
  const done = Math.min(ids.length - missing.length, needed);
  return { ids, any, missing, needed, done, isLocked: !isOwned(id) && done < needed };
}

// Whether the wild has it right now, or where else it comes from
function getWildInfo(p, id) {
  const source = getSource(p);
  if (source) return getSourceInfo(source);
  const only = onlyRegions(id);
  const evening = (state.regionalData.evening || []).includes(id)
    ? ", in the last hour before night"
    : "";
  const onlyThere = `It only appears while you are in ${only.join(" or ")}${evening}.`;
  if (state.collection.encounterable.has(resolveActualId(id))) {
    const regions = only.length ? [] : boostedRegions(p, id);
    return {
      status: "Can appear now",
      regions,
      text: "It can appear in the wild now.",
      detail: only.length
        ? onlyThere
        : regions.length
          ? `It's more common while you are in ${regions.join(" or ")}.`
          : "",
    };
  }
  const gen = generationOf(p);
  const genIsOn =
    gen &&
    [...state.collection.encounterable].some(
      (x) => x >= gen.start && x <= gen.end,
    );
  return {
    status: "Can't appear now",
    text: "It can't appear in the wild right now.",
    detail:
      gen && !genIsOn
        ? `${gen.name} is turned off in Settings.`
        : only.length
          ? onlyThere
          : "",
  };
}

// What stands between the player and this Pokémon, in words. Those are HTML, because
// a name can be in foil.
function getCatchInfo(p, id) {
  const { missing, isLocked, ...info } = getRequirementProgress(p, id);
  const { ids, any, needed, done } = info;

  if (isOwned(id)) {
    const unlocks = getUnlocks(id).filter((target) => !isOwned(target));
    info.status = "Caught";
    info.text = `You caught ${loreNameHtml(p)}.`;
    info.detail = unlocks.length ? `You need it for ${listNames(unlocks)}.` : "";
  } else if (isLocked) {
    info.status = done > 0 ? "In progress" : "Locked";
    info.text = any
      ? `First, catch ${listNames(ids, "or")}.`
      : `First, catch ${listNames(missing)}.`;
    info.detail = needed > 1 ? `${done}/${needed} caught.` : "";
  } else Object.assign(info, getWildInfo(p, id));
  return info;
}

function renderCatch(p, id) {
  const info = getCatchInfo(p, id);
  // Its picture says that it's caught, so say whether another one can appear.
  if (isOwned(id)) {
    Object.assign(info, getWildInfo(p, id));
    if (info.done < info.needed) info.status = "Can't appear now";
  }
  const facts = [["Status", info.status]];
  if (info.regions && info.regions.length)
    facts.push(["More common in", info.regions.join(", ")]);
  byId("catch-facts").innerHTML = factsHtml(facts);

  const source = getSource(p);
  // The requirements below say it already.
  const isExplained = !source || info.done < info.needed;
  byId("catch-source").classList.toggle("hidden", isExplained);
  if (!isExplained) {
    const items = source.item ? [source, source.other].filter(Boolean) : [];
    byId("source-item").innerHTML = items
      .map(
        ({ item, owned }) =>
          `<img src="../user_files/sprites/items/${item}.png" alt=""><span><b>${itemName(item)}</b><small>${owned || "None"} in your Bag</small></span>`,
      )
      .join("");
    // A few items are not in the downloaded sprites, but ship with Ankimon.
    byId("source-item").querySelectorAll("img").forEach((picture, i) => {
      picture.onerror = () => {
        picture.onerror = null;
        picture.src = `../addon_sprites/items/${items[i].item}.png`;
      };
    });
    byId("source-text").innerHTML = `${info.text} ${info.detail}`.trim();
  }

  const caption = (reqId) =>
    isOwned(reqId)
      ? "<small>Caught</small>"
      : `<small>${getVisibilityState(reqId) === 1 ? "Seen" : "Not met"}</small>`;
  const tiles = (ids) =>
    ids
      .filter((reqId) => state.fullSpeciesMap[reqId])
      .map((reqId) => {
        const target = state.fullSpeciesMap[reqId];
        return miniTileHtml(target, reqId, nameHtml(target, reqId), caption(reqId));
      })
      .join("");

  byId("catch-requirements").classList.toggle("hidden", !info.ids.length);
  byId("requirement-count").textContent = info.any
    ? "Any one"
    : `${info.done}/${info.needed}`;
  byId("requirement-list").innerHTML = tiles(info.ids);

  const unlocks = getUnlocks(id);
  byId("catch-unlocks").classList.toggle("hidden", !unlocks.length);
  byId("unlock-list").innerHTML = tiles(unlocks);
}

// ============================================================
// DISCOVERY MAP — tiered layout engine
// ============================================================

const MAP_EDGE = 54; // From the side of the map to the middle of a Pokémon

const APEX_IDS = new Set([493, 890, 1024, 1025, 800, 905]);
const TARGET_IDS = new Set([
  150, 249, 250, 384, 487, 490, 486, 645, 646, 647, 718, 773, 896, 897,
]);
const LEGENDARY_PREREQUISITE_IDS = new Set([
  483, 484, 243, 244, 245, 144, 145, 146, 377, 378, 379, 894, 895, 641, 642,
  640, 638, 639, 716, 717, 791, 792, 888, 889, 1014, 1015, 1016, 489, 898,
]);

function buildMapNodes(tierGap) {
  const nodes = {};
  const allIds = new Set();

  const legendaryTargetKeys = [
    150, 249, 250, 384, 487, 490, 486, 645, 646, 647, 718, 773, 800, 890, 896,
    897, 905, 1024, 1025, 493,
  ];

  const stack = [...legendaryTargetKeys];
  while (stack.length > 0) {
    const id = stack.pop();
    if (allIds.has(id)) continue;
    allIds.add(id);

    const reqs = state.prerequisites[id];
    if (reqs) {
      const ids =
        Array.isArray(reqs) && reqs[0] === "OR"
          ? reqs[1]
          : Array.isArray(reqs)
            ? reqs
            : [reqs];
      ids.forEach((r) => {
        if (typeof r === "number") stack.push(r);
      });
    }
  }

  const tiers = {};
  const memo = {};
  const getDepth = (id, visiting = new Set()) => {
    if (id in memo) return memo[id];
    if (visiting.has(id)) return 0; // break mutual prerequisite cycles
    const reqs = state.prerequisites[id];
    if (!reqs) return (memo[id] = 0);
    const ids =
      Array.isArray(reqs) && reqs[0] === "OR"
        ? reqs[1]
        : Array.isArray(reqs)
          ? reqs
          : [reqs];
    const validIds = ids.filter((r) => typeof r === "number" && allIds.has(r));
    if (validIds.length === 0) return (memo[id] = 0);

    visiting.add(id);
    let maxD = 0;
    validIds.forEach((rid) => {
      if (rid === id) return;
      maxD = Math.max(maxD, 1 + getDepth(rid, visiting));
    });
    visiting.delete(id);
    return (memo[id] = maxD);
  };

  allIds.forEach((id) => {
    nodes[id] = { tier: getDepth(id), x: 0, y: null };
  });

  let changed = true;
  while (changed) {
    changed = false;
    Object.entries(state.prerequisites).forEach(([tId, reqs]) => {
      const targetId = parseInt(tId);
      if (!nodes[targetId]) return;
      const ids =
        Array.isArray(reqs) && reqs[0] === "OR"
          ? reqs[1]
          : Array.isArray(reqs)
            ? reqs
            : [reqs];
      ids.forEach((rid) => {
        if (nodes[rid] && nodes[rid].tier >= nodes[targetId].tier) {
          nodes[rid].tier = nodes[targetId].tier - 1;
          changed = true;
        }
      });
    });
  }

  allIds.forEach((id) => {
    if (APEX_IDS.has(id)) nodes[id].tier = 3;
    else if (TARGET_IDS.has(id)) nodes[id].tier = 2;
  });

  const nodeTargets = {};
  allIds.forEach((id) => (nodeTargets[id] = new Set()));

  const allPrereqIds = new Set();
  Object.values(state.prerequisites).forEach((r) => {
    const ids =
      Array.isArray(r) && r[0] === "OR" ? r[1] : Array.isArray(r) ? r : [r];
    ids.forEach((id) => {
      if (typeof id === "number") allPrereqIds.add(id);
    });
  });
  const apexKeys = legendaryTargetKeys.filter(
    (id) => !allPrereqIds.has(id) || APEX_IDS.has(id),
  );

  apexKeys.forEach((targetId) => {
    const stack = [targetId];
    const visited = new Set();
    while (stack.length > 0) {
      const curr = stack.pop();
      if (visited.has(curr)) continue;
      visited.add(curr);

      if (allIds.has(curr)) nodeTargets[curr].add(targetId);

      const reqs = state.prerequisites[curr];
      if (reqs) {
        const ids =
          Array.isArray(reqs) && reqs[0] === "OR"
            ? reqs[1]
            : Array.isArray(reqs)
              ? reqs
              : [reqs];
        ids.forEach((r) => {
          if (typeof r === "number") stack.push(r);
        });
      }
    }
  });

  // DSU to group connected prerequisite components
  const parent = {};
  const find = (i) => {
    if (parent[i] === undefined) return i;
    let root = i;
    while (parent[root] !== undefined) {
      root = parent[root];
    }
    let curr = i;
    while (curr !== root) {
      let nxt = parent[curr];
      parent[curr] = root;
      curr = nxt;
    }
    return root;
  };
  const union = (i, j) => {
    const rootI = find(i);
    const rootJ = find(j);
    if (rootI !== rootJ) {
      parent[rootI] = rootJ;
    }
  };

  // Union each node with its prerequisites to form connected components
  allIds.forEach((id) => {
    const reqs = state.prerequisites[id];
    if (reqs) {
      const ids =
        Array.isArray(reqs) && reqs[0] === "OR"
          ? reqs[1]
          : Array.isArray(reqs)
            ? reqs
            : [reqs];
      ids.forEach((rid) => {
        if (typeof rid === "number" && allIds.has(rid)) {
          union(id, rid);
        }
      });
    }
  });

  const chains = {};
  allIds.forEach((id) => {
    const root = find(id);
    const gk = root.toString();
    if (!chains[gk]) chains[gk] = { ids: [] };
    chains[gk].ids.push(id);
  });

  const sortedGroupKeys = Object.keys(chains).sort((a, b) => {
    const maxA = Math.max(...chains[a].ids);
    const maxB = Math.max(...chains[b].ids);
    return maxA - maxB;
  });

  const TIER_X = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map(
    (i) => MAP_EDGE + i * tierGap,
  );
  const NODE_SPACING = 128;
  const CHAIN_GAP = 44;

  let totalContentHeight = 0;
  sortedGroupKeys.forEach((gk) => {
    const groupIds = chains[gk].ids;
    const groupNodesByTier = [[], [], [], [], [], []];
    groupIds.forEach((id) => {
      const t = nodes[id].tier;
      if (!groupNodesByTier[t]) groupNodesByTier[t] = [];
      groupNodesByTier[t].push(id);
    });
    const maxNodesInGroupTier = Math.max(
      1,
      ...groupNodesByTier.map((arr) => arr.length),
    );
    totalContentHeight += maxNodesInGroupTier * NODE_SPACING + CHAIN_GAP;
  });

  let currentYOffset = NODE_SPACING / 2 + 4;

  sortedGroupKeys.forEach((gk) => {
    const groupIds = chains[gk].ids;
    const groupNodesByTier = [[], [], [], []];
    groupIds.forEach((id) => {
      groupNodesByTier[nodes[id].tier].push(id);
    });

    const groupHeight =
      Math.max(1, ...groupNodesByTier.map((arr) => arr.length)) * NODE_SPACING;

    for (let t = groupNodesByTier.length - 1; t >= 0; t--) {
      const tierIds = groupNodesByTier[t];
      if (!tierIds || tierIds.length === 0) continue;

      tierIds.sort((a, b) => a - b);
      const tierHeight = tierIds.length * NODE_SPACING;

      tierIds.forEach((id, i) => {
        nodes[id].x = TIER_X[t];

        const children = [];
        Object.entries(state.prerequisites).forEach(([childId, reqs]) => {
          const rIds =
            Array.isArray(reqs) && reqs[0] === "OR"
              ? reqs[1]
              : Array.isArray(reqs)
                ? reqs
                : [reqs];
          if (rIds.includes(id) && nodes[childId] && nodes[childId].y !== null)
            children.push(nodes[childId]);
        });

        if (children.length > 0) {
          nodes[id].y =
            children.reduce((sum, c) => sum + c.y, 0) / children.length;
        } else {
          const groupStartY = currentYOffset + (groupHeight - tierHeight) / 2;
          nodes[id].y = groupStartY + i * NODE_SPACING;
        }
      });

      if (tierIds.length > 1) {
        for (let pass = 0; pass < 10; pass++) {
          tierIds.sort((a, b) => nodes[a].y - nodes[b].y);
          let moved = false;
          for (let i = 0; i < tierIds.length - 1; i++) {
            const n1 = nodes[tierIds[i]];
            const n2 = nodes[tierIds[i + 1]];
            const minD = NODE_SPACING;
            if (n2.y - n1.y < minD) {
              const overlap = minD - (n2.y - n1.y);
              n1.y -= overlap / 2;
              n2.y += overlap / 2;
              moved = true;
            }
          }
          if (!moved) break;
        }
      }
    }

    currentYOffset += groupHeight + CHAIN_GAP;
  });

  return { nodes, height: totalContentHeight, chains };
}

// ============================================================
// LINKS AND SPARKS ON THE MAP
// ============================================================

// Every Pokémon sends one spark in this time, wherever it is on the map. So
// sparks can join one behind the other, and split again.
const FLOW_SECONDS = 4; // The same in ankidex.css
const FLOW_SPEED = 32; // Pixels a second, up to a junction

// Pokémon that are needed for the same ones share a junction.
function getJunctions(nodes) {
  const junctions = new Map();
  Object.entries(state.prerequisites).forEach(([target, reqs]) => {
    if (!nodes[target]) return;
    const from = asRequirements(reqs)
      .ids.filter((id) => nodes[id])
      .sort((a, b) => nodes[a].y - nodes[b].y);
    if (!from.length) return;
    const key = from.join();
    if (!junctions.has(key)) junctions.set(key, { from, to: [] });
    junctions.get(key).to.push(parseInt(target));
  });
  return [...junctions.values()].map((junction) => {
    const { from, to } = junction;
    const ys = to.map((id) => Math.round(nodes[id].y));
    const left = Math.max(...from.map((id) => nodes[id].x)) + 50;
    const right = Math.min(...to.map((id) => nodes[id].x)) - 50;
    // When many lead to many, they share a stretch between joining and forking.
    const shared = from.length > 1 && to.length > 1 ? (right - left) / 6 : 0;
    const middle = (left + right) / 2;
    const y = Math.round((Math.min(...ys) + Math.max(...ys)) / 2);
    // Meet a Pokémon that is almost level, so that the line has no small step.
    const level = from.find((id) => Math.abs(nodes[id].y - y) <= 4);
    return {
      ...junction,
      y: level ? Math.round(nodes[level].y) : y,
      joinX: Math.round(middle - shared),
      forkX: Math.round(middle + shared),
      caught: from.filter(isOwned),
    };
  });
}

// The stretches of line at a junction. Each is drawn once, and `from` says whose
// sparks are on it.
function getStretches({ from, to, y, joinX, forkX }, nodes) {
  const stretches = [];
  const at = (id) => [nodes[id].x, Math.round(nodes[id].y)];
  const above = from.filter((id) => at(id)[1] < y);
  const below = from.filter((id) => at(id)[1] > y).reverse();
  [above, below].forEach((side) =>
    side.forEach((id, i) => {
      const [x, srcY] = at(id);
      const next = i + 1 < side.length ? at(side[i + 1])[1] : y;
      const corner = [joinX, srcY];
      if (i === 0) {
        stretches.push({ from: [id], to, points: [[x, srcY], corner, [joinX, next]] });
        return;
      }
      stretches.push({ from: [id], to, points: [[x, srcY], corner] });
      // In the order in which they file in
      const joined = from.filter((other) => side.indexOf(other) >= 0 && side.indexOf(other) <= i);
      stretches.push({ from: joined, to, points: [corner, [joinX, next]] });
    }),
  );
  from
    .filter((id) => at(id)[1] === y)
    .forEach((id) => stretches.push({ from: [id], to, points: [at(id), [joinX, y]] }));
  if (forkX > joinX)
    stretches.push({ from, to, isJoined: true, points: [[joinX, y], [forkX, y]] });
  to.forEach((id) => {
    const [x, idY] = at(id);
    const dstY = Math.abs(idY - y) <= 4 ? y : idY;
    stretches.push({
      from,
      to: [id],
      isJoined: true,
      share: 1 / to.length,
      points: [[forkX, y], [forkX, dstY], [x, dstY]],
    });
  });
  stretches.forEach((stretch) => {
    stretch.length = stretch.points
      .slice(1)
      .reduce((sum, [px, py], i) => {
        const [qx, qy] = stretch.points[i];
        return sum + Math.abs(px - qx) + Math.abs(py - qy);
      }, 0);
  });
  return stretches;
}

function linksHtml(nodes) {
  const junctions = getJunctions(nodes);
  const lines = [];
  const sparks = [];

  // When a spark gets to a Pokémon, and how many first ones it is made of. It
  // comes out on the other side with one more: that Pokémon's own.
  const arrival = {};
  const load = {};
  const loadOf = (id) => (load[id] || 0) + 1;
  const visited = new Set();
  const visit = (junction, i) => {
    if (visited.has(junction)) return;
    visited.add(junction);
    const { from, to, caught, y, joinX, forkX } = junction;
    from.forEach((id) => {
      const before = junctions.findIndex((other) => other.to.includes(id));
      if (before >= 0) visit(junctions[before], before);
    });
    const travel = (id) =>
      (joinX - nodes[id].x + Math.abs(Math.round(nodes[id].y) - y)) / FLOW_SPEED;
    // The sparks file in, so that none of them collide. Each one gets there when
    // the one before it has gone through.
    const passing = caught.map((id) => {
      const { size, tail } = sparkSize(loadOf(id));
      return Math.min(0.75, (size + tail + 4) / FLOW_SPEED);
    });
    const all = passing.reduce((sum, seconds) => sum + seconds, 0);
    const squeeze = Math.min(1, 2 / all);
    junction.turns = {};
    let after = 0;
    caught.forEach((id, n) => {
      const seconds = passing[n] * squeeze;
      junction.turns[id] = { after, seconds };
      after += seconds;
    });
    // The first Pokémon in a tree send theirs early enough, and trees don't beat
    // in time with each other.
    const waiting = caught.filter((id) => arrival[id] !== undefined);
    junction.time = waiting.length
      ? Math.max(
          ...waiting.map(
            (id) => arrival[id] + travel(id) - junction.turns[id].after,
          ),
        )
      : (i * 1.3) % FLOW_SECONDS;
    junction.boost = Math.min(2, 0.5 + caught.length / 2);
    if (!caught.length) return;
    to.forEach((id) => {
      const distance =
        nodes[id].x - joinX + Math.abs(Math.round(nodes[id].y) - y);
      arrival[id] = junction.time + distance / (FLOW_SPEED * junction.boost);
      load[id] = caught.reduce((sum, src) => sum + loadOf(src), 0) / to.length;
    });
  };
  junctions.forEach(visit);

  junctions.forEach((junction) => {
    const { caught, y, joinX, forkX, time, boost, turns } = junction;
    getStretches(junction, nodes).forEach((stretch) => {
      const { from, to, points, length, isJoined, share = 1 } = stretch;
      const riders = from.filter((id) => caught.includes(id));
      const ends = `data-from="${from.join(" ")}" data-to="${to.join(" ")}"`;
      const d = `M${points.map((p) => p.join(" ")).join("L")}`;
      // Dashes go on from one stretch to the next.
      const [endX, endY] = points[points.length - 1];
      const left = isJoined ? 0 : Math.abs(endY - y) + joinX - endX;
      if (!riders.length) {
        lines.push(
          `<path class="discovery-line" style="--from: ${-length - left}px" ${ends} d="${d}"/>`,
        );
        return;
      }
      lines.push(
        `<path class="discovery-line line-met" style="--type: ${linkColor(riders, to)}" ${ends} d="${d}"/>`,
      );
      // When the head of a spark is at the start of this stretch
      const speed = isJoined ? FLOW_SPEED * boost : FLOW_SPEED;
      const start = !isJoined
        ? time - (length + left) / FLOW_SPEED
        : points[0][0] === joinX
          ? time
          : time + (forkX - joinX) / speed;
      sparks.push(
        ...sparkHtml(
          riders.map((id) => ({ id, load: loadOf(id) * share, ...turns[id] })),
          speed,
          start,
          `${ends} d="${d}"`,
        ),
      );
    });
  });
  return `<g>${lines.join("")}</g><g>${sparks.join("")}</g>`;
}

const typeOf = (id) => {
  const p = state.fullSpeciesMap[id];
  return p && p.types ? p.types[0].toLowerCase() : "normal";
};

// A link has the color of the Pokémon it comes from. Where different ones have
// joined, it has the color of the one they lead to, once the player has met it.
function linkColor(riders, to) {
  const types = new Set(riders.map(typeOf));
  if (types.size === 1) return `var(--type-${[...types][0]})`;
  if (getVisibilityState(to[0]) === 0) return "var(--accent-blue)";
  return `var(--type-${typeOf(to[0])})`;
}

// The size of a spark on its first leg. The more Pokémon it carries, the longer
// and thicker it is.
function sparkSize(load) {
  const specks = load < 2 ? 1 : load < 5 ? 2 : 3;
  return {
    size: Math.min(40, 2 * Math.round(4 * load)),
    tail: 8 * specks,
    width: load < 2 ? 4 : load < 5 ? 6 : 8,
  };
}

// A pixel comet. Those that have joined fly as one, with a stripe for each that
// is as long as the time it took to file in. At a fork both halves stay as long
// and get thinner, so that nothing is lost.
function sparkHtml(riders, speed, start, attributes) {
  const gap = speed * FLOW_SECONDS;
  const all = sparkSize(riders.reduce((sum, rider) => sum + rider.load, 0));
  return riders.map(({ id, load, after, seconds }, i) => {
    const isJoined = riders.length > 1;
    const own = isJoined ? seconds * speed : sparkSize(load).size;
    // A stripe reaches the next one, without a seam.
    const size = 2 * Math.ceil(own / 2);
    const tail = i === riders.length - 1 ? all.tail : 0;
    const dashes = [...Array(tail / 4).fill(4), size];
    const from = tail + size + speed * (start + after);
    return `<path class="discovery-spark" style="--type: var(--type-${typeOf(id)}); --width: ${all.width}px; --gap: ${gap}px; --from: ${from.toFixed(1)}px" stroke-dasharray="${dashes.join(" ")} ${gap - tail - size}" ${attributes}/>`;
  });
}

const mapState = {
  isDragging: false,
  lineElements: [], // Cache for performance
  width: 0, // Of the page when the map was drawn
};

function fitMap() {
  if (byId("map-canvas-area").clientWidth !== mapState.width) renderDiscoveryMap();
}

function renderDiscoveryMap() {
  const canvas = byId("map-canvas-area");
  if (!canvas.clientWidth) return; // Hidden, so it stays dirty.
  state.mapDirty = false;
  mapState.width = canvas.clientWidth;
  const focused = document.activeElement.closest(".discovery-node");

  // Four columns fill the width, and a narrow window scrolls.
  const gap = Math.max(
    128,
    Math.min(260, Math.floor((canvas.clientWidth - 2 * MAP_EDGE - 12) / 3)),
  );
  const { nodes, height, chains } = buildMapNodes(gap);
  const width = 2 * MAP_EDGE + 3 * gap;
  const content = byId("discovery-map-content");
  content.style.width = `${width}px`;
  content.style.height = `${height}px`;
  const svg = byId("discovery-svg");
  svg.setAttribute("width", width);
  svg.setAttribute("height", height);

  svg.innerHTML = linksHtml(nodes);
  mapState.lineElements = Array.from(svg.querySelectorAll("path"));

  byId("discovery-nodes").innerHTML = Object.entries(nodes)
    .filter(([id]) => state.fullSpeciesMap[id])
    .sort(([, a], [, b]) => a.y - b.y || a.x - b.x)
    .map(([key, pos]) => {
      const id = parseInt(key);
      const p = state.fullSpeciesMap[id];
      const visState = getVisibilityState(id);
      let nodeState = getNodeState(id);
      if (
        nodeState === "available" &&
        !state.collection.encounterable.has(resolveActualId(id))
      )
        nodeState = "locked";
      const mark = {
        caught: icon("ball", "Caught", "mark caught-mark"),
        available: "",
      }[nodeState];
      return `<button class="discovery-node px-notch ${STATUS[visState]} state-${nodeState}" data-id="${id}" style="left: ${pos.x}px; top: ${Math.round(pos.y)}px">${pictureHtml(p)}<span class="name">${nameHtml(p, id)}</span>${mark === undefined ? icon("lock", "Locked", "mark") : mark}</button>`;
    })
    .join("");

  const ids = Object.keys(nodes).map(Number);
  const groups = Object.values(chains);
  state.mapProgress = {
    caught: ids.filter(isOwned).length,
    total: ids.length,
    chains: groups.length,
    // A chain is done once one of its targets is caught.
    chainsDone: groups.filter((chain) =>
      chain.ids.some(
        (id) => (APEX_IDS.has(id) || TARGET_IDS.has(id)) && isOwned(id),
      ),
    ).length,
  };
  markSelected();
  if (focused) focusOn(findTile(focused.dataset.id));
}

function highlightChain(id) {
  if (mapState.isDragging) return;
  const chainIds = id ? getChainIds(id) : new Set();
  byId("discovery-svg").classList.toggle("has-active", chainIds.size > 0);
  const isInChain = (ids) =>
    ids.split(" ").some((other) => chainIds.has(parseInt(other)));
  mapState.lineElements.forEach((line) => {
    // Only highlight if both ends are part of the connected chain
    line.classList.toggle(
      "line-active",
      isInChain(line.dataset.from) && isInChain(line.dataset.to),
    );
  });
}

function setupMapDragging() {
  const canvas = byId("map-canvas-area");
  let start = null;
  canvas.addEventListener("mousedown", (e) => {
    if (e.button !== 0 || e.target.closest(".discovery-node")) return;
    mapState.isDragging = true;
    start = {
      x: e.clientX + canvas.scrollLeft,
      y: e.clientY + canvas.scrollTop,
    };
    canvas.classList.add("dragging");
  });
  window.addEventListener("mousemove", (e) => {
    if (!mapState.isDragging) return;
    canvas.scrollTo(start.x - e.clientX, start.y - e.clientY);
  });
  window.addEventListener("mouseup", () => {
    mapState.isDragging = false;
    canvas.classList.remove("dragging");
  });
}

function getChainIds(id) {
  const ids = new Set([id]);
  const stack = [id];
  // Find all ancestors (prerequisites)
  while (stack.length > 0) {
    const curr = stack.pop();
    const reqs = state.prerequisites[curr];
    if (reqs) {
      const rIds =
        Array.isArray(reqs) && reqs[0] === "OR"
          ? reqs[1]
          : Array.isArray(reqs)
            ? reqs
            : [reqs];
      rIds.forEach((rid) => {
        if (typeof rid === "number" && !ids.has(rid)) {
          ids.add(rid);
          stack.push(rid);
        }
      });
    }
  }
  // Find all descendants (unlocks)
  stack.push(id);
  while (stack.length > 0) {
    const curr = stack.pop();
    Object.entries(state.prerequisites).forEach(([tId, reqs]) => {
      const targetId = parseInt(tId);
      const rIds =
        Array.isArray(reqs) && reqs[0] === "OR"
          ? reqs[1]
          : Array.isArray(reqs)
            ? reqs
            : [reqs];
      if (rIds.includes(curr) && !ids.has(targetId)) {
        ids.add(targetId);
        stack.push(targetId);
      }
    });
  }
  return ids;
}

function getNodeState(id) {
  if (state.collection.owned.has(resolveActualId(id))) return "caught";
  const reqs = state.prerequisites[id];
  if (!reqs) return "available";
  let metCount = 0,
    total = 0;
  if (Array.isArray(reqs) && reqs[0] === "OR") {
    const any = reqs[1].some(
      (rid) => typeof rid === "number" && state.collection.owned.has(resolveActualId(rid)),
    );
    return any ? "available" : "locked";
  } else {
    const ids = Array.isArray(reqs) ? reqs : [reqs];
    ids.forEach((rid) => {
      if (typeof rid === "number") {
        total++;
        if (state.collection.owned.has(resolveActualId(rid))) metCount++;
      }
    });
    if (metCount === total) return "available";
    if (metCount > 0) return "in-progress";
    return "locked";
  }
}

// ============================================================
// DIALOGUE BOX
// ============================================================

function entryText(p) {
  const forme = p.forme || "";
  if (state.flavor[p.actual_id]) return state.flavor[p.actual_id];
  if (forme.includes("Mega"))
    return "Mega Evolution has filled it with energy, changing its body and making it far stronger.";
  if (forme.includes("Gmax"))
    return "Gigantamaxing has made it enormous, changing its body and making it far stronger.";
  return state.flavor[p.species_id] || "Its entry hasn't been written yet.";
}

// Its entry, with its name in foil. "Galarian Meowth" in Meowth's entry is another one.
function entryHtml(p) {
  const text = entryText(p);
  const { name } = state.fullSpeciesMap[p.species_id] || p;
  if (text.includes(`Galarian ${name}`)) return escapeHtml(text);
  return text.split(name).map(escapeHtml).join(foilHtml(p.actual_id, name));
}

function describePokemon(id) {
  const p = state.fullSpeciesMap[id] || state.speciesMap[id];
  const visState = getVisibilityState(id);
  const info = getCatchInfo(p, id);
  const pokemon = p.actual_id;
  if (state.ui.mode === "discovery")
    return { text: info.text, detail: info.detail, pokemon };
  if (visState === 2) return { text: entryHtml(p), pokemon };
  if (getSource(p) && !getRequirementProgress(p, id).isLocked)
    return { text: info.text, detail: info.detail, pokemon };
  return {
    text:
      visState === 1
        ? `You have seen ${loreNameHtml(p)}. Catch it to read its entry.`
        : "You haven't met this Pokémon yet.",
    detail: `${info.text} ${info.detail}`.trim(),
    pokemon,
  };
}

const HELP = "[data-help], [data-id], [data-tab]";

const TAB_HELP = {
  about: "Its size, color and Abilities.",
  stats: "Its base stats, before level and training.",
  catch: "Where it appears, and what you need to catch first.",
};

// What to say about it, as HTML, and which Pokémon to show. `status` is only for one
// that stands for something else, so that it isn't drawn as the player's own.
function helpFor(element) {
  if (element && element.dataset.tab)
    return {
      text: TAB_HELP[element.dataset.tab] || escapeHtml(state.evolutionNote),
      pokemon: byId("det-sprite").dataset.sprite,
    };
  if (element && element.dataset.help) {
    const { help, detail = "", pokemon = ROTOM, status = "caught" } = element.dataset;
    const isOwn = element.matches(".detail-row");
    return {
      text: escapeHtml(help),
      detail: escapeHtml(detail),
      pokemon,
      status: isOwn ? "" : status,
    };
  }
  const id = element ? element.dataset.id : state.ui.selectedPokemonId;
  if (id) return describePokemon(parseInt(id));
  if (state.ui.mode === "discovery")
    return {
      text: "Some Legendary Pokémon only appear after you catch others.",
      detail: "Each one you catch makes the stream stronger. Drag to move the map.",
      pokemon: ROTOM,
      status: "caught",
    };
  return {
    text: "Point at a Pokémon to read its entry.",
    detail: "Click it for its stats, evolutions and how to catch it.",
    pokemon: ROTOM,
    status: "caught",
  };
}

// The words are HTML. `status` is for a Pokémon that isn't shown as the player's own.
function tell(text, detail = "", pokemon = ROTOM, status = "") {
  byId("dialogue-text").innerHTML = text;
  byId("dialogue-detail").innerHTML = detail;
  byId("dialogue-words").scrollTop = 0;
  const known = status || STATUS[getVisibilityState(parseInt(pokemon))];
  byId("dialogue-picture").className = `picture ${known}`;
  const sprite = byId("dialogue-sprite");
  if (sprite.dataset.sprite !== String(pokemon)) {
    const p = state.speciesMap[pokemon] || state.fullSpeciesMap[pokemon];
    sprite.dataset.sprite = pokemon;
    sprite.dataset.species = p ? p.species_id : pokemon;
    sprite.src = getSpritePath(pokemon, "static");
  }
}

// Explain the element, or the chosen Pokémon when there is none.
function showHelp(element) {
  clearTimeout(showHelp.timer);
  // During a rare sighting, the box has its own story to tell.
  if (!state.sighting) {
    const { text, detail, pokemon, status } = helpFor(element);
    tell(text, detail, pokemon, status);
  }

  // The gold cursor, in the places that use one
  document
    .querySelectorAll(".dex-tile.current, .detail-row.current")
    .forEach((el) => el.classList.remove("current"));
  if (element && element.matches(".dex-tile, .detail-row"))
    element.classList.add("current");
  playTileSeal(element);
  highlightChain(
    element && element.matches(".discovery-node")
      ? parseInt(element.dataset.id)
      : state.ui.selectedPokemonId,
  );
}

// ============================================================
// MOUSE AND KEYBOARD
// ============================================================

const FOCUSABLE = "button, input";

// When the list is laid out again, another Pokémon can end up under a mouse that
// didn't move. The player isn't pointing at that one.
let lastPointer = null;
let restingPointer = null;

function focusOn(element) {
  if (!element) return false;
  element.focus({ preventScroll: true });
  element.scrollIntoView({ block: "nearest", inline: "nearest" });
  return true;
}

// The closest control in the direction of the arrow key
function closestInDirection(from, candidates, dx, dy, mustLineUp) {
  const a = from.getBoundingClientRect();
  let best = null;
  let bestScore = Infinity;
  candidates.forEach((el) => {
    if (el === from) return;
    const b = el.getBoundingClientRect();
    if (!b.width) return;
    const ahead = dx
      ? dx * ((b.left + b.right) / 2 - (a.left + a.right) / 2)
      : dy * ((b.top + b.bottom) / 2 - (a.top + a.bottom) / 2);
    if (ahead < 5) return;
    const aside = dx
      ? Math.max(0, b.top - a.bottom, a.top - b.bottom)
      : Math.max(0, b.left - a.right, a.left - b.right);
    if (mustLineUp && aside > 0) return;
    const off = dx
      ? Math.abs(b.top - a.top)
      : Math.abs(b.left - a.left);
    const score = ahead + 3 * aside + off / 4;
    if (score < bestScore) [best, bestScore] = [el, score];
  });
  return best;
}

// Where the keyboard starts
function getStart() {
  if (isListCovered()) return byId("close-detail");
  return state.ui.mode === "discovery"
    ? document.querySelector(".discovery-node[aria-current]") ||
        document.querySelector(".discovery-node")
    : document.querySelector('.dex-tile[tabindex="0"]');
}

// The arrow keys work like a D-pad, first inside a part of the page and then
// into the next part.
function moveFocus(dx, dy) {
  const from = document.activeElement;
  const zone = from && from.closest("[data-zone]");
  if (!zone || from === zone) return focusOn(getStart());

  // An open dropdown keeps the cursor until the player picks or leaves.
  const menu = from.closest(".picker-menu");
  let inside = Array.from((menu || zone).querySelectorAll(FOCUSABLE));
  if (from.matches(".dex-tile")) {
    // There can be a thousand tiles, so only measure the ones nearby.
    const index = inside.indexOf(from);
    inside = inside.slice(Math.max(0, index - 40), index + 41);
  }
  // On the map, the next Pokémon in a chain can be higher or lower.
  const mustLineUp = dx !== 0 && !from.matches(".discovery-node");
  const next = closestInDirection(from, inside, dx, dy, mustLineUp);
  if (next || menu) return focusOn(next) || true;

  const outside = [];
  document.querySelectorAll("[data-zone]").forEach((other) => {
    if (other === zone) return;
    const box = other.getBoundingClientRect();
    if (!box.width || (other.closest(".browser") && isListCovered())) return;
    // Tiles share one tab stop, but any that is on screen can be reached.
    other.querySelectorAll(FOCUSABLE).forEach((el) => {
      const b = el.getBoundingClientRect();
      const y = (b.top + b.bottom) / 2;
      if (b.width && y > box.top && y < box.bottom) outside.push(el);
    });
  });
  return focusOn(closestInDirection(from, outside, dx, dy, false));
}

function onKeyDown(e) {
  if (e.defaultPrevented || e.isComposing || e.metaKey || e.ctrlKey || e.altKey)
    return;
  if (!byId("nav-menu").classList.contains("hidden")) return;
  const search = byId("pokemon-search");
  const target = document.activeElement;

  if (e.key === "Escape") {
    const picker = getOpenPicker();
    if (picker) {
      openMenu(null);
      picker.querySelector("[aria-haspopup]").focus();
    } else if (state.ui.searchQuery && target === search) setSearch("");
    else if (state.ui.selectedPokemonId) leaveDetails();
    return;
  }
  if (
    e.key === "/" &&
    target !== search &&
    state.ui.mode === "collection"
  ) {
    e.preventDefault();
    search.focus();
    search.select();
    return;
  }
  const [dx, dy] =
    {
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
    }[e.key] || [];
  if (dx === undefined) return;
  // The search field keeps the keys it needs.
  if (target === search && e.key !== "ArrowDown") return;
  if (target.matches(".picker > [aria-expanded=true]") && dy > 0) {
    // Step from the button into its open list.
    e.preventDefault();
    focusOn(target.parentElement.querySelector(".picker-menu button"));
    return;
  }
  if (moveFocus(dx, dy)) e.preventDefault();
}

function setSearch(text) {
  byId("pokemon-search").value = text;
  state.ui.searchQuery = text.toLowerCase().trim();
  applyFiltersAndRender();
}

function onClick(e) {
  const el = e.target.closest("button, .detail-row");
  const picker = e.target.closest(".picker");
  if (el && el.matches(".picker > [aria-haspopup]")) {
    openMenu(picker === getOpenPicker() ? null : picker);
    return;
  }
  if (!picker) openMenu(null);
  if (!el) return;
  if (el.closest(".px-menu")) {
    // One choice, so the dropdown is done.
    openMenu(null);
    picker.querySelector("[aria-haspopup]").focus();
  }
  const { id, dex, filter, view, tab, type, sort } = el.dataset;
  if (sort) {
    state.ui.sortMode = sort;
    applyFiltersAndRender();
    byId("pokemon-grid").scrollTop = 0;
  } else if (id) {
    selectPokemon(parseInt(id));
    showHelp(el.isConnected ? el : null);
  } else if (dex) openDex(dex);
  else if (filter) {
    state.ui.activeFilter = filter;
    applyFiltersAndRender();
  } else if (view) {
    state.ui.viewMode = view;
    syncControls();
  } else if (tab) {
    state.ui.tabs[state.ui.mode] = tab;
    state.ui.tabForOne = "";
    showTab();
  } else if (type) {
    const types = state.ui.selectedTypes;
    if (!types.delete(type)) types.add(type);
    applyFiltersAndRender();
  }
}

function setupEventListeners() {
  const search = byId("pokemon-search");
  search.addEventListener("input", () => setSearch(search.value));
  byId("clear-search").addEventListener("click", () => {
    setSearch("");
    search.focus();
  });
  byId("clear-filters").addEventListener("click", clearFilters);
  byId("empty-clear").addEventListener("click", clearFilters);
  byId("sprite-toggle").addEventListener("click", (e) => {
    state.ui.spriteMode =
      state.ui.spriteMode === "static" ? "animated" : "static";
    state.mapDirty = true;
    applyFiltersAndRender();
    if (state.ui.selectedPokemonId) selectPokemon(state.ui.selectedPokemonId);
    showHelp(e.currentTarget);
  });
  byId("close-detail").addEventListener("click", leaveDetails);

  document.addEventListener("click", onClick);
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("contextmenu", (e) => e.preventDefault());
  // A dragged picture loses its filter, which would show what a silhouette hides.
  document.addEventListener("dragstart", (e) => e.preventDefault());

  // The dialogue box follows the pointer and the keyboard. Between two parts its
  // words wait a moment, so that they don't blink. Links go dark right away.
  let pointed = null;
  const follow = (e) => {
    if (mapState.isDragging || e.pointerType === "touch") return;
    const choice = e.target.closest(".px-menu button");
    if (choice) choice.focus({ preventScroll: true });
    const element = e.target.closest(HELP);
    if (element === pointed) return;
    pointed = element;
    rollForSighting(element);
    if (element) showHelp(element);
    else {
      clearTimeout(showHelp.timer);
      showHelp.timer = setTimeout(() => showHelp(null), 100);
      highlightChain(state.ui.selectedPokemonId);
    }
  };
  const isResting = ({ clientX: x, clientY: y }) =>
    restingPointer &&
    Math.hypot(x - restingPointer.x, y - restingPointer.y) < 1;
  document.addEventListener("pointerover", (e) => isResting(e) || follow(e));
  document.addEventListener("pointermove", (e) => {
    lastPointer = { x: e.clientX, y: e.clientY };
    if (!restingPointer || isResting(e)) return;
    restingPointer = null;
    follow(e);
  });
  document.addEventListener("wheel", () => (restingPointer = null), { passive: true });
  document.documentElement.addEventListener("pointerleave", () => {
    pointed = null;
    showHelp(null);
  });
  document.addEventListener("focusin", (e) => {
    const element = e.target.closest(HELP);
    if (element && e.target.matches(":focus-visible")) {
      rollForSighting(element);
      showHelp(element);
    }
    if (e.target.matches(".dex-tile")) setTabStop(e.target);
  });

  // Image events don't bubble, so catch them on the way down.
  document.addEventListener(
    "error",
    (e) => {
      const { sprite, species } = e.target.dataset || {};
      if (sprite)
        handleSpriteError(e.target, parseInt(sprite), parseInt(species));
    },
    true,
  );
  byId("det-sprite").addEventListener("load", fitSprite);

  let resizing;
  window.addEventListener("resize", () => {
    clearTimeout(resizing);
    resizing = setTimeout(() => {
      fitSprite();
      if (state.ui.selectedPokemonId)
        selectPokemon(state.ui.selectedPokemonId);
      state.mapDirty = true;
      if (state.ui.mode === "discovery") applyFiltersAndRender();
    }, 120);
  });

  setupMapDragging();
}
