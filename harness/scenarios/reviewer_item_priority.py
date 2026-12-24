"""Exercise the real reviewer item picker on a disposable Tier 2 profile.

Run with python -m harness.scenarios.reviewer_item_priority. Each target is
a specific example of a useful option, not a prediction of player choices.
"""

import csv
import math
import random
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from harness.fixtures import build_pokemon
from harness.scenarios.feature_check import _boot

MIXED = """
potion super-potion hyper-potion max-potion moomoo-milk berry-juice fresh-water
soda-pop lemonade poke-doll smoke-ball fluffy-tail poke-ball revive oran-berry
choice-band choice-specs choice-scarf air-balloon assault-vest rocky-helmet eviolite
covert-cloak expert-belt leftovers black-sludge wide-lens life-orb light-ball magnet
charcoal black-glasses mystic-water shell-bell amulet-coin lucky-egg everstone
flame-plate x-speed twisted-spoon
""".split()
EXPANDED = (
    MIXED
    + """
flame-orb toxic-orb protective-pads cell-battery luck-incense wise-glasses soft-sand
black-belt hard-stone miracle-seed never-melt-ice focus-sash gengarite full-restore
metal-coat quick-claw silver-powder safety-goggles heavy-duty-boots kings-rock thick-club
dragon-fang soul-dew ice-stone spell-tag quick-powder muscle-band elixir shiny-charm
scope-lens absorb-bulb iron-ball rare-candy focus-band iron-plate ice-gem water-stone
wacan-berry utility-umbrella blunder-policy clear-amulet silk-scarf poison-barb fairy-gem
smooth-rock water-gem sharp-beak sweet-heart energy-powder energy-root
""".split()
)
ESCAPES = ("poke-doll", "smoke-ball", "fluffy-tail")
CASH = ("amulet-coin", "luck-incense")
PIKACHU = ("Pikachu", "thunderbolt quickattack irontail surf")
ESPEON = ("Espeon", "psychic")
GENGAR = ("Gengar", "shadowball sludgebomb thunderbolt focusblast")
CHARIZARD = ("Charizard", "flamethrower")
GARCHOMP = ("Garchomp", "earthquake dragonclaw flamethrower crunch")
PIDGEOT = ("Pidgeot", "tackle")
ALAKAZAM = ("Alakazam", "psychic firepunch")

# Expected reason, acceptable item(s), companion, opponent, low opponent HP.
CASES = [
    ("guard", "air-balloon", PIKACHU, ("Dugtrio", "earthquake"), False),
    ("contact", "rocky-helmet", ESPEON, ("Snorlax", "bodyslam"), False),
    ("guard", "assault-vest", ESPEON, ("Gengar", "shadowball"), False),
    (
        "guard",
        "assault-vest",
        ("Dragonair", "dragonpulse waterfall"),
        ("Glaceon", "icebeam"),
        False,
    ),
    (
        "guard",
        "eviolite",
        ("Kadabra", "psychic thunderpunch"),
        ("Raticate", "bite"),
        False,
    ),
    ("secondary", "covert-cloak", ESPEON, ("Jolteon", "thunderbolt"), False),
    ("contact", "rocky-helmet", GENGAR, ALAKAZAM, False),
    ("contact", "rocky-helmet", PIKACHU, PIDGEOT, False),
    (
        "speed",
        "choice-scarf",
        ("Charizard", "flamethrower dragonclaw"),
        ("Gengar", "shadowball"),
        False,
    ),
    ("guard", "air-balloon", PIKACHU, GARCHOMP, False),
    ("attack", "choice-band", ("Snorlax", "bodyslam crunch"), PIDGEOT, False),
    ("attack", "choice-specs", ESPEON, PIDGEOT, False),
    ("attack", "light-ball", PIKACHU, PIDGEOT, False),
    ("attack", "expert-belt", ESPEON, ("Machamp", "crosschop"), False),
    ("attack", "twisted-spoon", ESPEON, PIDGEOT, False),
    ("attack", "charcoal", CHARIZARD, ("Venusaur", "earthquake"), False),
    ("attack", "mystic-water", ("Blastoise", "surf"), ("Golem", "earthquake"), False),
    ("attack", "thick-club", ("Cubone", "boneclub"), ("Raichu", "quickattack"), False),
    ("attack", "life-orb", CHARIZARD, ("Venusaur", "tackle"), False),
    ("attack", "wide-lens", ("Maushold", "populationbomb"), PIDGEOT, False),
    ("recovery", "leftovers", ESPEON, ("Gengar", "shadowball"), False),
    ("recovery", "black-sludge", GENGAR, ALAKAZAM, False),
    ("escape", ESCAPES, PIKACHU, ("Pidgeot", "wingattack"), False),
    ("escape", ESCAPES, ESPEON, ("Wobbuffet", "counter", "Shadow Tag"), False),
    ("xp", "lucky-egg", ESPEON, PIDGEOT, True),
    ("xp", "lucky-egg", PIKACHU, GARCHOMP, True),
    ("cash", CASH, PIKACHU, GARCHOMP, False),
    ("cash", CASH, ESPEON, PIDGEOT, True),
    (
        "pads",
        "protective-pads",
        ("Snorlax", "bodyslam"),
        ("Pikachu", "irontail", "Static"),
        False,
    ),
    (
        "battery",
        "cell-battery",
        ("Snorlax", "bodyslam"),
        ("Pikachu", "thunderbolt"),
        False,
    ),
]


def pokemon(species, moves, ability=None):
    return build_pokemon(dict(species=species, moves=moves.split(), ability=ability))


def set_hp(poke, hp):
    poke.hp = poke.current_hp = hp


def check_first_page(s, rank, catalogue):
    from Ankimon.pyobj.translator import LANG_NUMBERS, LANG_PATHS

    s.settings.config.update(
        {
            "battle.automatic_battle": 0,
            "trainer.cash_reward_interval": 10,
            "trainer.cash_earned_today": 0,
            "trainer.cash_reward_amount": 100,
        }
    )
    positions = {}
    for language in LANG_PATHS:
        number = next(i for i, code in LANG_NUMBERS.items() if code == language)
        s.settings.config["misc.language"] = number
        s.translator.change_language(number)
        for index, (reason, target, ours, theirs, near_defeat) in enumerate(CASES):
            main, enemy = pokemon(*ours), pokemon(*theirs)
            if near_defeat:
                set_hp(enemy, 1)
            s.tracker.total_reviews = 9 if reason == "cash" else 5
            goals = (target,) if isinstance(target, str) else target
            for keys in (MIXED, EXPANDED, catalogue):
                if not any(k in keys for k in goals):
                    continue
                for hp in (main.max_hp, main.max_hp // 3):
                    if target == "life-orb" and hp < main.max_hp:
                        continue
                    set_hp(main, hp)
                    rows = rank(main, enemy, keys)
                    case = index, hp, len(keys)
                    info = language, case, target, [r.key for r in rows[:10]]
                    pos = next(
                        (
                            i
                            for i, r in enumerate(rows, 1)
                            if r.usable and r.key in goals
                        ),
                        None,
                    )
                    assert pos and pos <= 10, info
                    row = rows[pos - 1]
                    assert (row.match.kind if row.match else row.action) == reason, info
                    assert positions.setdefault(case, pos) == pos, info
    count = len(positions) * len(LANG_PATHS)
    print(
        f"PASS {count} first-page checks across {len(CASES)} examples and {len(LANG_PATHS)} languages, last target at row {max(positions.values())}"
    )


def subsets(keys):
    for n in range(1, len(keys) + 1):
        yield from combinations(keys, n)


def check_heals(rank):
    from Ankimon.functions.hp_recovery import HEAL_ITEMS, heal_item_amount

    main = pokemon(*ESPEON)
    enemy = pokemon("Gengar", "shadowball sludgebomb", "Cursed Body")
    base = [k for k in MIXED if k not in HEAL_ITEMS]
    rng = random.Random(1155)
    count = 0

    def check(limit, hp, keys):
        nonlocal count
        main.max_hp = limit
        set_hp(main, hp)
        rows = rank(main, enemy, [*keys, *base])
        heals = [r for r in rows if r.action == "heal"]
        assert len(heals) == len(keys)
        if hp in (0, limit):
            assert all(not r.usable and r.heal == 0 for r in heals)
        else:
            missing = limit - hp
            sizes = {
                key: max(flat, math.ceil(limit * frac))
                for key in keys
                for flat, frac in [HEAL_ITEMS[key]]
            }
            best = min(
                (v for v in sizes.values() if v >= missing), default=max(sizes.values())
            )
            assert rows[0].usable and sizes[rows[0].key] == best, (
                hp,
                limit,
                rows[0],
                sizes,
            )
            assert all(r.heal == min(missing, sizes[r.key]) for r in heals)
        count += 1

    for limit in (1, 18, 54, 99, 145, 210, 300, 455, 714):
        for hp in range(limit + 1):
            check(limit, hp, HEAL_ITEMS)
        for pair in combinations(HEAL_ITEMS, 2):
            for hp in {
                max(1, min(limit, limit - heal_item_amount(k, limit) + delta))
                for k in pair
                for delta in (-1, 0, 1)
            }:
                check(limit, hp, pair)
    # Vary the deficit deterministically across every nonempty combination.
    for keys in subsets(HEAL_ITEMS):
        limit = rng.randint(20, 714)
        check(limit, rng.randint(1, limit - 1), keys)
    print(f"PASS {count} healing checks")


def check_escape(rank):
    main = pokemon(*PIKACHU)
    enemy = pokemon("Wobbuffet", "counter")
    base = [k for k in MIXED if k not in ESCAPES]
    count = 0
    for ability, types, held, opposing, hp, keys in product(
        ("Static", "Run Away", "Shadow Tag"),
        (["Electric"], ["Electric", "Ghost"]),
        ("smoke-ball", "leftovers", ""),
        ("Shadow Tag", "Keen Eye"),
        (1, main.max_hp - 1, main.max_hp),
        subsets(ESCAPES),
    ):
        main.ability, main.type, main.held_item = ability, types, held
        enemy.ability = opposing
        set_hp(main, hp)
        rows = rank(main, enemy, [*keys, *base])
        trapped = (
            ability == "Static"
            and "Ghost" not in types
            and held != "smoke-ball"
            and opposing == "Shadow Tag"
        )
        if trapped:
            assert {r.key for r in rows[: len(keys)]} == set(keys)
            if hp < main.max_hp:
                assert rows[len(keys)].action == "heal"
        else:
            assert rows[0].action == ("equip" if hp == main.max_hp else "heal")
        count += 1
    print(f"PASS {count} escape and trapping checks")


def check_exclusions(s, rank):
    from Ankimon.functions import encounter_functions as encounters
    from Ankimon.poke_engine_hooks import prepare_battle_state
    from Ankimon.study_day import study_day_key

    main, enemy = pokemon(*CHARIZARD), pokemon("Gengar", "shadowball")
    state = prepare_battle_state(main, enemy, None, 1)
    battle = SimpleNamespace(
        new_state=state, mutator_full_reset=0, collected_pokemon_ids=set()
    )

    def suggestions():
        return {r.key for r in rank(main, enemy, EXPANDED, battle) if r.match}

    before = deepcopy((main.to_dict(), enemy.to_dict(), random.getstate()))
    held = state.user.active.item
    assert "choice-scarf" in suggestions()
    state.trick_room = True
    assert "choice-scarf" not in suggestions()
    assert state.user.active.item == held and state.trick_room
    assert before == (main.to_dict(), enemy.to_dict(), random.getstate())

    battle.new_state = None
    main = pokemon("Espeon", "psychic unknownmove")
    enemy = pokemon("Snorlax", "bodyslam")
    assert "twisted-spoon" in suggestions()
    assert (
        not {"choice-scarf", "eviolite", "black-sludge", "assault-vest"} & suggestions()
    )
    main.held_item = "choice-specs"
    assert not {"choice-specs", "twisted-spoon", "life-orb"} & suggestions()
    main = pokemon("Pikachu", "thunderbolt")
    set_hp(main, 1)
    assert "life-orb" not in suggestions()
    enemy = pokemon("Lanturn", "surf", "Volt Absorb")
    assert not {"magnet", "light-ball", "choice-specs"} & suggestions()
    main = pokemon("Gengar", "explosion growl", "Levitate")
    enemy = pokemon("Dugtrio", "earthquake")
    assert not {"air-balloon", "life-orb", "choice-band"} & suggestions()

    main = pokemon("Pikachu", "quickattack")
    enemy = pokemon("Pikachu", "thunderbolt", "Static")
    assert not {"protective-pads", "covert-cloak"} & suggestions()
    main = pokemon("Eevee", "quickattack tackle bite swift")
    enemy = pokemon("Flaaffy", "thunderbolt firepunch tackle bulldoze", "Static")
    set_hp(main, 10)
    set_hp(enemy, 1)
    s.tracker.total_reviews = 9
    rows = rank(main, enemy, EXPANDED)
    assert len({r.match.kind for r in rows if r.match}) >= 9
    assert rows[0].action == "heal" and any(r.action == "escape" for r in rows[:10])
    usable = [r.key for r in rows if r.usable]
    assert set(usable[-2:]) == {"black-sludge", "life-orb"}

    main, enemy = pokemon(*ESPEON), pokemon(*PIDGEOT)
    config = s.settings.config
    s.tracker.total_reviews = 5
    assert "lucky-egg" not in suggestions() and not set(CASH) & suggestions()
    set_hp(enemy, 1)
    assert "lucky-egg" in suggestions()
    main.level = 100
    config["misc.remove_level_cap"] = False
    assert "lucky-egg" not in suggestions()
    main.level = 50
    config["battle.auto_catch_wishlist"] = [enemy.id]
    assert "lucky-egg" not in suggestions()
    config["battle.auto_catch_wishlist"] = []
    config["battle.automatic_battle"] = 1
    assert "lucky-egg" not in suggestions()
    with patch.object(encounters, "_auto_battle_override", "defeat"):
        assert "lucky-egg" in suggestions()
        enemy.tier = "Legendary"
        assert "lucky-egg" not in suggestions()
    enemy.tier = "Normal"
    config["battle.automatic_battle"] = 2
    with patch.object(encounters, "_auto_battle_override", "catch"):
        assert "lucky-egg" not in suggestions()
    config["battle.automatic_battle"] = 3
    config["battle.auto_catch_scope"] = "history"
    assert "lucky-egg" not in suggestions()
    battle.collected_pokemon_ids.add(enemy.id)
    assert "lucky-egg" in suggestions()
    config["battle.auto_catch_scope"] = "collection"
    s.tracker.owned_pokemon_ids = []
    assert "lucky-egg" not in suggestions()
    s.tracker.owned_pokemon_ids = [enemy.id]
    assert "lucky-egg" in suggestions()
    enemy.shiny = True
    assert "lucky-egg" not in suggestions()
    s.tracker.total_reviews = 9
    config["trainer.last_cash_reward_date"] = study_day_key()
    config["trainer.cash_earned_today"] = 300
    assert not set(CASH) & suggestions()
    config["trainer.cash_earned_today"] = 299
    assert set(CASH) <= suggestions()
    main.held_item = "luck-incense"
    assert not set(CASH) & suggestions()
    print("PASS live battle isolation, ineffective items, auto-catch, XP and cash caps")


def run():
    d, app, db, pc = _boot()
    from Ankimon.pyobj.battle_items import _battle_items
    from Ankimon.singletons import get_item_window

    bag = get_item_window()
    path = Path(__file__).resolve().parents[2] / "src/Ankimon/data_files/items.csv"
    with path.open(encoding="utf-8") as f:
        catalogue = {r["identifier"]: int(r["category_id"]) for r in csv.DictReader(f)}
    stacks = {
        key: dict(
            item=key, type="TM" if cat == 37 else None, quantity=1, category_id=cat
        )
        for key, cat in catalogue.items()
    }
    with patch.object(bag, "read_items_file") as inventory:

        def rank(main, enemy, keys, battle=None):
            inventory.return_value = [stacks[k] for k in keys]
            choices = _battle_items(bag, main, enemy, battle)
            # What it holds has its place at the top of the second page.
            held = [r for r in choices if r.action == "equipped"]
            rows = [r for r in choices if r.action != "equipped"]
            assert [r.key for r in held] == ([main.held_item] if main.held_item else [])
            assert choices == rows[:10] + held + rows[10:]
            # More of it can still be used up, such as a second Smoke Ball.
            spare = bag.battle_item_action(main.held_item or "") in ("heal", "escape")
            assert {r.key for r in rows} == set(keys) - (
                set() if spare else {main.held_item}
            )
            assert all(a.usable or not b.usable for a, b in zip(rows, rows[1:]))
            return rows

        check_first_page(d.services, rank, catalogue)
        check_exclusions(d.services, rank)
        check_escape(rank)
        check_heals(rank)


if __name__ == "__main__":
    run()
