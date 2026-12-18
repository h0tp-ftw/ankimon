from .pokemon_obj import PokemonObject
from datetime import datetime
from ..functions.pokedex_functions import extract_ids_from_file
from ..utils import random_battle_scene
from ..services import services
import re

try:
    from PyQt6.QtCore import QTimer
except Exception:
    # Headless (agent harness / tests): no Qt event loop. The session/card
    # timers are purely cosmetic, so stub them out so the tracker still
    # constructs and runs. start()/stop()/timeout.connect() become no-ops.
    class _NoOpSignal:
        def connect(self, *args, **kwargs):
            pass

    class QTimer:  # type: ignore[no-redef]
        def __init__(self, *args, **kwargs):
            self.timeout = _NoOpSignal()

        def start(self, *args, **kwargs):
            pass

        def stop(self, *args, **kwargs):
            pass


class AnkimonTracker:
    def __init__(self, trainer_card):
        # Object bindings
        self.trainer_card = trainer_card

        # Card reviews
        self.last_review_grade = None
        self.card_ratings_count = {"again": 0, "hard": 0, "good": 0, "easy": 0}
        self.total_reviews = 0

        self.current_mode = "idle"

        # Session and card timers
        self.session_timer = QTimer()
        self.session_timer.timeout.connect(self.update_session_timer)
        self.card_timer = QTimer()
        self.card_timer.timeout.connect(self.update_card_timer)
        self.cards_battle_round = 0

        # Time tracking
        self.session_time_elapsed = 0
        self.card_time_elapsed = 0
        self.session_time = 0

        # Tracking for multiplier
        self.multiplier = 1
        self.multiplier_card_ratings_count = {
            "again": 0,
            "hard": 0,
            "good": 0,
            "easy": 0,
        }
        self.cards_until_calc_multiplier = self._get_cards_per_round()

        self.card_streak = 0  # Streak for follow up right cards

        self.streak_days = []  # List to track [date, streak]
        self.check_streak()

        self.main_pokemon = None
        self.enemy_pokemon = None

        self.pokemon_stats = {}

        # Track Pokemon Battle Cards
        self.cry_counter = 0
        self.attack_counter = 0
        self.slp_counter = 0

        # battlescene
        self.randomize_battle_scene()

        # Check if Pokemon is already caught
        self.owned_pokemon_ids = extract_ids_from_file()
        self.pokemon_in_collection = False

        self.pokemon_encounter = 0  # mode for pokemon encounter
        self.general_card_count_for_battle = (
            0  # count for general card count for battle
        )
        self.caught = 0  # check if pokemon is caught
        self.faint_processed = False  # guard against duplicate faint processing
        # Set from the Ankimon > Game menu: flee from the wild Pokemon on the
        # next battle round. Cleared whenever a new encounter is rolled.
        self.flee_requested = False

        # Start the session timer when the object is initialized
        self.start_session_timer()

    def _get_cards_per_round(self) -> int:
        try:
            from ..battle_loop import _get_cards_per_round
            return max(1, _get_cards_per_round())
        except Exception:
            return 2

    def get_total_reviews(self):
        col = services.col
        if col is None:
            # Inside Anki the collection is live on mw; fall back to it so the
            # count is always current (services.col may be unset at addon load).
            try:
                from aqt import mw

                col = mw.col
            except Exception:
                col = None
        if col is None:
            return 0
        try:
            # Query Anki's database directly for review logs since today's
            # scheduler cutoff. This is language-agnostic, robust, and honours
            # custom day boundaries. ``day_cutoff`` is tomorrow's rollover, so
            # subtract 24h (86400s) to reach the start of today; revlog ids are
            # epoch milliseconds. (Subtracting the day fixes the runaway
            # cash-reward bug from counting against tomorrow's boundary.)
            cutoff = col.sched.day_cutoff
            return col.db.scalar(
                "SELECT count() FROM revlog WHERE id > ?", (cutoff - 86400) * 1000
            )
        except Exception:
            # Fall back to parsing the localized "studied today" string if the
            # database query fails (e.g. a stub/mock collection). The review
            # count is the first number in every locale's phrasing (decimals
            # like "1.5 minutes" only appear later), but locales group large
            # counts with thousands separators ("1,234" / "1.234" / "1 234" /
            # no-break spaces), so match the whole first numeric token and
            # strip the separators before converting.
            try:
                text = col.studied_today()
                # Separators: space, no-break space (U+00A0), narrow
                # no-break space (U+202F), period and comma, grouping
                # digits in threes.
                sep = r"[ \u00a0\u202f.,]"
                match = re.search(rf"\d+(?:{sep}\d{{3}})*", text)
                if match:
                    return int(re.sub(sep, "", match.group(0)))
            except Exception:
                pass
        return 0

    def set_main_pokemon(self, pokemon):
        """Set the main Pokémon being used."""
        if isinstance(pokemon, PokemonObject):
            self.main_pokemon = pokemon

    def set_enemy_pokemon(self, pokemon):
        """Set the enemy Pokémon being fought against."""
        if isinstance(pokemon, PokemonObject):
            self.enemy_pokemon = pokemon

    def check_streak(self):
        """Check and update streak_days based on today's date."""
        today = datetime.today().date()

        if not self.streak_days:
            # Initialize streak if it doesn't exist
            self.streak_days = [[today, 1]]
            return

        # Retrieve the last recorded date and streak count
        last_date, current_streak = self.streak_days[0]

        if last_date == today:
            # No need to update if today is already recorded
            return

        # Calculate the difference in days between today and the last recorded date
        days_difference = (today - last_date).days

        if days_difference == 1:
            # If it's exactly 1 day ago, increase the streak
            self.streak_days[0] = [today, current_streak + 1]
        elif days_difference > 1:
            # If it's more than 1 day, reset the streak
            self.streak_days[0] = [today, 1]

    def get_main_pokemon_stats(self):
        """Retrieve the stats of the main Pokémon."""
        if self.main_pokemon:
            return self.main_pokemon.get_stats()
        return None

    def get_enemy_pokemon_stats(self):
        """Retrieve the stats of the enemy Pokémon."""
        if self.enemy_pokemon:
            return self.enemy_pokemon.get_stats()
        return None

    def add_pokemon(self, pokemon):
        """Add a PokemonObject to the tracker."""
        if isinstance(pokemon, PokemonObject):
            self.pokemon_stats[pokemon.id] = pokemon.get_stats()

    def update_pokemon_stats(self, pokemon):
        """Update stats of a given PokemonObject in the tracker."""
        if pokemon.id in self.pokemon_stats:
            self.pokemon_stats[pokemon.id] = pokemon.get_stats()

    def get_pokemon_stats(self, pokemon_id):
        """Retrieve stats of a specific Pokémon by its ID."""
        return self.pokemon_stats.get(pokemon_id)

    def review(self, grade, *, multiplier_grade=None):
        """Track review statistics based on the grade.

        ``multiplier_grade``, when set, is the grade that enters the
        battle-damage window. Streak and the session grade tallies still
        follow ``grade``, so Ignore Learning Cards can keep a learning
        answer from lowering damage without recording a button the user
        did not press.
        """
        if multiplier_grade is None:
            multiplier_grade = grade
        if grade not in ("again", "hard", "good", "easy"):
            raise ValueError("Invalid grade type")
        if multiplier_grade not in ("again", "hard", "good", "easy"):
            raise ValueError("Invalid grade type")

        self.last_review_grade = grade
        if grade == "again":
            # Reset streak
            self.card_streak = 0
        else:
            # Increment streak
            self.card_streak += 1
        self.card_ratings_count[grade] += 1
        self.multiplier_card_ratings_count[multiplier_grade] += 1

        # Stop the card timer after answering
        self.reset_card_timer()

        self.cards_until_calc_multiplier -= 1
        # After 2 cards - calculate multiplier
        if self.cards_until_calc_multiplier <= 0:
            self.cards_until_calc_multiplier = self._get_cards_per_round()
            self.calc_multiply_card_rating()

    # def update_streak(self, new_day):
    #    """Update the streak for daily reviews (each position represents a day)."""
    #    if not self.streak_days or self.streak_days[-1] != new_day:
    #        self.streak_days.append(new_day)  # Add a new day to the streak_days array

    def get_stats(self):
        """Get all the tracked statistics."""
        return {
            "total_reviews": self.get_total_reviews(),
            "card_streak": self.card_streak,
            "card_ratings_count": self.card_ratings_count,
            "multiplier": self.multiplier,
            "multiplier_card_ratings_count": self.multiplier_card_ratings_count,
            "card_time_elapsed": self.card_time_elapsed,
            "session_time": self.session_time_elapsed,  # Include session time here
            "current_mode": self.current_mode,
            "streak_days": self.streak_days,
            "main_pokemon": self.get_main_pokemon_stats(),
            "enemy_pokemon": self.get_enemy_pokemon_stats(),
        }

    def start_card_timer(self):
        """Start the card answer timer."""
        self.card_time_elapsed = 0  # Reset for each new card
        self.card_timer.start(1000)  # Update every second

    def stop_card_timer(self):
        """Stop the card answer timer."""
        self.card_timer.stop()

    def update_card_timer(self):
        """Update the card timer for each second spent on a card."""
        self.card_time_elapsed += 1

    def start_session_timer(self):
        """Start the session timer."""
        self.session_time_elapsed = 0  # Reset session timer on new session
        self.session_timer.start(1000)  # Session timer updates every second

    def stop_session_timer(self):
        """Stop the session timer."""
        self.session_timer.stop()

    def update_session_timer(self):
        """Increment the total session time each second."""
        self.session_time_elapsed += 1

    def calc_multiply_card_rating(self):
        """Calculate the multiplier based on recent card rating counts."""

        max_points = sum(self.multiplier_card_ratings_count.values()) * 10
        if max_points == 0:
            max_points = 20

        multiply_sum = (
            self.multiplier_card_ratings_count["easy"] * 20
            + self.multiplier_card_ratings_count["hard"] * 5
            + self.multiplier_card_ratings_count["good"] * 10
        )

        self.multiplier = multiply_sum / max_points
        # Reset card ratings count for next round
        self.multiplier_card_ratings_count = {
            "again": 0,
            "hard": 0,
            "good": 0,
            "easy": 0,
        }

    def reset_timers(self):
        """Reset both the session and card timers."""
        self.session_time_elapsed = 0

    def reset_card_timer(self):
        self.card_time_elapsed = 0

    # def check_pokecoll_in_list(self):
    #    owned_pokemon_ids = self.owned_pokemon_ids
    #    id = self.enemy_pokemon.id
    #    self.pokemon_in_collection = False
    #    for num in owned_pokemon_ids:
    #        if num == id:
    #            self.pokemon_in_collection = True

    def get_ids_in_collection(self):
        try:
            owned_pokemon_ids = []
            owned_pokemon_ids = extract_ids_from_file()
            self.owned_pokemon_ids = owned_pokemon_ids
        except Exception as e:
            services.ui.report_error(
                e,
                "Error: from AnkimonTracker with function extract_ids_from_file",
            )

    # def get_badges(self):
    #    pass

    def randomize_battle_scene(self):
        enemy = getattr(services, "enemy_pokemon", None)
        enemy_id = getattr(enemy, "id", None) if enemy is not None else None
        self.battlescene_file = random_battle_scene(enemy_id=enemy_id)
