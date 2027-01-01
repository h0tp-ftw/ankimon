"""Rank a snapshot of the bag without spending an item or advancing a turn."""

from typing import NamedTuple, Optional

from ..services import services
from .status_cures import STATUS_CURE_ITEMS, item_key
from ..poke_engine_hooks import BattleItemMatch, battle_item_matchups
from ..poke_engine_hooks.patches.abilities import held_item_works, traps_player


class BattleItemChoice(NamedTuple):
    key: str
    label: str
    quantity: int
    action: str
    heal: int = 0
    waste: int = 0
    match: Optional[BattleItemMatch] = None
    chance: float = 0  # Percent, for a Poké Ball
    cures: tuple = ()  # The status conditions that it would cure now

    @property
    def usable(self):
        # An equipped item can be taken off.
        return (
            self.action in ("escape", "ball", "equip", "equipped")
            or self.heal > 0
            or bool(self.cures)
        )

    @property
    def is_ball(self):
        # Also while it has to wait for the next turn. It keeps its row then, or the
        # number that threw it would use another item.
        return self.action in ("ball", "ball_wait")

    def heal_order(self):
        # Restore as much as possible, wasting as little as possible. Break
        # equal-strength ties by spending from the larger stack first.
        return (-self.heal, self.waste, -self.quantity, self.key.casefold(), self.key)

    def ball_order(self):
        # The best chance first, but never suggest wasting a Master Ball.
        master = self.key.lower() == "master-ball"
        return (master, -self.chance, -self.quantity, self.key)

    def cure_order(self):
        # Confusion costs nothing here and ends with the battle, so it comes last.
        # Keep a Full Restore for its HP, and a Full Heal for other conditions.
        return (
            self.cures == ("confusion",),
            self.action == "heal",
            len(STATUS_CURE_ITEMS[item_key(self.key)]),
            -self.quantity,
            self.key.casefold(),
            self.key,
        )


def _xp_opportunity(main, enemy, battle):
    """Favour Lucky Egg near a defeat, never for a known automatic catch."""
    from .encounter_functions import (
        _enemy_protected_by_auto_catch,
        auto_catch_uses_collection,
        get_auto_battle_override,
        get_auto_battle_setting,
        is_on_catch_wishlist,
    )
    from .iv_comparison import always_catches_stronger

    if enemy.hp * 4 > enemy.max_hp:
        return False
    settings = services.settings
    if main.level >= 100 and not settings.get("misc.remove_level_cap", False):
        return False
    auto = get_auto_battle_setting(settings)
    override = get_auto_battle_override() if auto else None
    if override:
        return override == "defeat" and not _enemy_protected_by_auto_catch(enemy)
    wishlist = settings.get("battle.auto_catch_wishlist", [])
    if is_on_catch_wishlist(enemy.id, wishlist):
        return False
    if not auto:
        return True
    if (
        auto == 1
        or enemy.shiny
        or _enemy_protected_by_auto_catch(enemy)
        or always_catches_stronger(enemy, settings)
    ):
        return False
    if auto == 3:
        # Use existing snapshots only. The final catch decision rechecks
        # ownership when the wild Pokémon faints.
        ids = (
            services.tracker.owned_pokemon_ids
            if auto_catch_uses_collection(settings)
            else getattr(battle, "collected_pokemon_ids", ())
        )
        return enemy.id in (ids or ())
    return True


def _cash_opportunity():
    """Use the review counter already maintained by the battle loop."""
    from ..study_day import study_day_key

    settings = services.settings
    try:
        interval = int(settings.get("trainer.cash_reward_interval", 10))
        amount = int(settings.get("trainer.cash_reward_amount", 100))
        earned = int(settings.get("trainer.cash_earned_today", 0))
    except (ValueError, TypeError):
        return False
    if interval <= 0 or (services.tracker.total_reviews + 1) % interval:
        return False
    if earned and settings.get("trainer.last_cash_reward_date", "") != study_day_key():
        earned = 0
    return 0 < amount < 400 - earned


def _equipment(choices, main, enemy, battle, poison_type):
    keys = [c.key for c in choices if c.action == "equip"]
    if not keys or not enemy or min(main.current_hp, enemy.hp) <= 0:
        return {}
    try:
        matches = battle_item_matchups(
            main,
            enemy,
            keys,
            live_state=getattr(battle, "new_state", None),
            reset=getattr(battle, "mutator_full_reset", 1),
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        ArithmeticError,
        IndexError,
    ):
        # Suggestions are optional. Incomplete legacy combatants must still
        # be able to heal, escape, equip and search the full bag.
        matches = {}
    held = (main.held_item or "").lower()
    recovery = {"leftovers"} if held_item_works(main, enemy) else set()
    if recovery and poison_type:
        recovery.add("black-sludge")
    money = {"amulet-coin", "luck-incense"}
    for key in keys:
        if key.lower() in recovery and held not in recovery:
            matches[key] = BattleItemMatch("recovery")
        elif key == "lucky-egg" and _xp_opportunity(main, enemy, battle):
            matches[key] = BattleItemMatch("xp")
    if held not in money and money.intersection(keys) and _cash_opportunity():
        for key in money.intersection(keys):
            matches[key] = BattleItemMatch("cash")
    return matches


def rank_battle_items(choices, main, enemy, page_size, battle=None):
    """Give distinct useful actions a first-page slot before repeated alternatives."""
    trapped = traps_player(enemy, main)
    best_heal = min(
        (c for c in choices if c.heal), key=BattleItemChoice.heal_order, default=None
    )
    best_ball = min(
        (c for c in choices if c.is_ball),
        key=BattleItemChoice.ball_order,
        default=None,
    )
    best_cure = min(
        (c for c in choices if c.cures), key=BattleItemChoice.cure_order, default=None
    )
    poison_type = any(t.lower() == "poison" for t in main.type or ())
    matches = _equipment(choices, main, enemy, battle, poison_type)
    injured = main.current_hp < main.max_hp

    def priority(choice):
        if choice.is_ball:
            return (7 if choice is best_ball else 8, 1, choice.ball_order())
        if not choice.usable:
            return (10,)
        if choice.action == "escape":
            return (0 if trapped else 7, 0, -choice.quantity, choice.key)
        if choice is best_heal:
            return (1,)
        if choice is best_cure:
            return (1, 1)  # Right after the best heal
        if choice.heal or choice.cures:
            return (8, 0, choice.heal_order())
        match = matches.get(choice.key)
        if not match:
            # HP-costing gear is still available, below other equipment.
            key = choice.key.lower()
            risk = (key == "black-sludge" and not poison_type) or (
                key == "life-orb" and injured
            )
            return (9, risk)
        if match.kind == "recovery":
            group = 2 if injured else 6
        elif match.kind in ("xp", "cash"):
            group = 3
        elif match.kind == "attack":
            group = 4
        else:
            group = 5
        # Changing UI language must not change the preferred shortcut.
        return (group, -match.score, choice.key.casefold(), choice.key)

    choices.sort(key=lambda c: (priority(c), c.label.casefold(), c.key))
    # A four-move set can have a dozen power boosters. Keep the best of
    # each effect, a heal, a ball and an escape reachable without paging. Preserve
    # the usual order whenever all useful choices already fit.
    featured = [
        c
        for c in choices
        if c is best_heal
        or c is best_cure
        or c is best_ball
        or c.action == "escape"
        or c.key in matches
    ]
    if len(featured) > page_size:
        first = {}
        for c in featured:
            role = matches[c.key].kind if c.key in matches else c.action
            if c is best_cure and c is not best_heal:
                role = "cure"
            if trapped and role == "escape":
                role = c.key
            first.setdefault(role, c)
        # More effects than slots can coincide on a reward turn. Preserve
        # an immediate exit even then. Trapped exits are already first.
        front = list(first.values())[:page_size]
        if "escape" in first and first["escape"] not in front:
            front[-1] = first["escape"]
        promoted = set(front)
        choices.sort(key=lambda c: c not in promoted)
    return [
        c._replace(match=matches[c.key]) if c.key in matches else c for c in choices
    ]
