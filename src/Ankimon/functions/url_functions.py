from PyQt6.QtGui import QDesktopServices
from PyQt6.QtCore import QUrl

SHOWDOWN_TEAMBUILDER_URL = "https://play.pokemonshowdown.com/teambuilder"
POKEATHLON_URL = "https://play.pokeathlon.com/"


def _is_mariomon_id(species_id) -> bool:
    try:
        pid = int(species_id)
    except (TypeError, ValueError, OverflowError):
        return False
    return 20001 <= pid <= 20162


def _resolve_slot_species_id(slot, db_obj):
    if isinstance(slot, dict) and slot.get("id") is not None:
        return slot.get("id")
    ind_id = slot.get("individual_id") if isinstance(slot, dict) else slot
    if not ind_id or db_obj is None or not hasattr(db_obj, "get_pokemon"):
        return None
    try:
        mon = db_obj.get_pokemon(ind_id)
    except Exception:
        return None
    if mon is None:
        return None
    return mon.get("id") if isinstance(mon, dict) else getattr(mon, "id", None)


def is_main_mariomon(main_pokemon=None, db=None) -> bool:
    """Return True when the active Main companion is a Mariomon (20001..20162)."""
    try:
        from ..services import services
    except Exception:
        services = None

    main_obj = (
        main_pokemon
        if main_pokemon is not None
        else getattr(services, "main_pokemon", None)
    )
    db_obj = db if db is not None else getattr(services, "db", None)

    main_id = (
        main_obj.get("id")
        if isinstance(main_obj, dict)
        else getattr(main_obj, "id", None)
    )
    if main_id is None and db_obj is not None and hasattr(db_obj, "get_main_pokemon"):
        try:
            main_row = db_obj.get_main_pokemon() or {}
            main_id = main_row.get("id")
        except Exception:
            main_id = None
    return _is_mariomon_id(main_id)


def has_mariomon_in_team(db=None) -> bool:
    """Return True when at least one slot in the active team is a Mariomon."""
    try:
        from ..services import services
    except Exception:
        services = None

    db_obj = db if db is not None else getattr(services, "db", None)
    if db_obj is None or not hasattr(db_obj, "get_team"):
        return False
    try:
        team = db_obj.get_team() or []
    except Exception:
        return False
    return any(_is_mariomon_id(_resolve_slot_species_id(slot, db_obj)) for slot in team)


def has_any_mariomon_captured(main_pokemon=None, db=None) -> bool:
    """Return True when Main, Team, or any captured record is a Mariomon."""
    if is_main_mariomon(main_pokemon=main_pokemon, db=db) or has_mariomon_in_team(db=db):
        return True
    try:
        from ..services import services
    except Exception:
        services = None

    db_obj = db if db is not None else getattr(services, "db", None)
    if db_obj is None:
        return False
    if hasattr(db_obj, "execute"):
        try:
            row = db_obj.execute(
                "SELECT 1 FROM captured_pokemon WHERE pokedex_id BETWEEN 20001 AND 20162 LIMIT 1"
            ).fetchone()
            return row is not None
        except Exception:
            pass
    if hasattr(db_obj, "get_all_pokemon"):
        try:
            rows = db_obj.get_all_pokemon() or []
            return any(_is_mariomon_id((r or {}).get("id")) for r in rows)
        except Exception:
            return False
    return False


def is_mariomon_pokeathlon_eligible(main_pokemon=None, db=None) -> bool:
    """Return True when Main or Team includes a Mariomon (pure or mixed)."""
    return has_mariomon_in_team(db=db) or is_main_mariomon(
        main_pokemon=main_pokemon, db=db
    )


def open_browser_window():
    # Open PokePaste in the default web browser
    url = "https://pokepast.es/"
    QDesktopServices.openUrl(QUrl(url))


def open_pokeathlon():
    """Open Pokéathlon (the Mariomon-capable Showdown fork) directly."""
    QDesktopServices.openUrl(QUrl(POKEATHLON_URL))


# Define the function to open the Pokémon Showdown Team Builder (or Pokéathlon for Mariomon)
def open_team_builder():
    # Specify the URL of the Pokémon Showdown Team Builder or Pokéathlon
    team_builder_url = (
        POKEATHLON_URL
        if is_mariomon_pokeathlon_eligible()
        else SHOWDOWN_TEAMBUILDER_URL
    )

    # Open the Team Builder in the default web browser
    QDesktopServices.openUrl(QUrl(team_builder_url))

def rate_addon_url():
    # Specify the URL of the Anki addon
    rating_url = "https://ankiweb.net/shared/review/1908235722"

    # Open the Anki addon in the default web browser
    QDesktopServices.openUrl(QUrl(rating_url))

def report_bug():
    # Specify the URL of the Ankimon issue tracker
    bug_url = "https://github.com/h0tp-ftw/ankimon/issues"

    # Open the Ankimon issue tracker in the default web browser
    QDesktopServices.openUrl(QUrl(bug_url))

def join_discord_url():
    # Specify the URL of the discord invite
    discord_url = "https://discord.gg/hcq53X5mcu"

    # Open the discord invite in the default web browser
    QDesktopServices.openUrl(QUrl(discord_url))

def open_leaderboard_url():
    # Specify the URL of the Ankimon leaderboard
    leaderboard_url = "https://leaderboard.ankimon.com/"

    # Open the leaderboard in the default web browser
    QDesktopServices.openUrl(QUrl(leaderboard_url))