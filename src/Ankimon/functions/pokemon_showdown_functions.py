import json

from aqt import mw
from aqt.qt import QDialog, QLabel,Qt, QVBoxLayout
from PyQt6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout, QLineEdit

from ..functions.pokedex_functions import get_pretty_name_for_name, search_pokedex
from ..functions.url_functions import (
    POKEATHLON_URL,
    _is_mariomon_id,
    has_any_mariomon_captured,
    has_mariomon_in_team,
    is_main_mariomon,
    open_browser_window,
    open_pokeathlon,
)

from ..utils import save_error_code

from ..services import services
from ..singletons import main_pokemon, logger
from ..pyobj.error_handler import show_warning_with_traceback

def _export_species_name(raw_name, species_id) -> str:
    if _is_mariomon_id(species_id):
        pretty = get_pretty_name_for_name(raw_name)
        if pretty:
            return pretty
    return raw_name

def export_to_pkmn_showdown():
    # Create a main window
    window = QDialog(mw)
    db_obj = getattr(services, "db", None) or getattr(mw, "ankimon_db", None)
    use_pokeathlon = is_main_mariomon(main_pokemon=main_pokemon, db=db_obj)
    window.setWindowTitle(
        "Export Main Mariomon to Pokeathlon" if use_pokeathlon else "Export Pokemon to Pkmn Showdown"
    )
    for stat, value in main_pokemon.ev.items():
        if value == 0:
            main_pokemon.ev[stat] += 1
    # EV dict was mutated in place; __setattr__ doesn't catch dict-item
    # changes, so drop the cached CP manually.
    main_pokemon.invalidate_cp_cache()

    pokemon_type_text = ' '.join(t.capitalize() for t in main_pokemon.type)
    main_species = _export_species_name(
        main_pokemon.name, getattr(main_pokemon, "id", None)
    )

    # Format the Pokemon info
    pokemon_info = "{} ({})\nAbility: {}\nLevel: {}\nType: {}\nEVs: {} HP / {} Atk / {} Def / {} SpA / {} SpD / {} Spe\nIVs: {} HP / {} Atk / {} Def / {} SpA / {} SpD / {} Spe ".format(
        main_species,
        main_pokemon.gender,
        main_pokemon.ability,
        main_pokemon.level,
        pokemon_type_text,
        main_pokemon.ev["hp"],
        main_pokemon.ev["atk"],
        main_pokemon.ev["def"],
        main_pokemon.ev["spa"],
        main_pokemon.ev["spd"],
        main_pokemon.ev["spe"],
        main_pokemon.iv["hp"],
        main_pokemon.iv["atk"],
        main_pokemon.iv["def"],
        main_pokemon.iv["spa"],
        main_pokemon.iv["spd"],
        main_pokemon.iv["spe"]
    )
    for attack in main_pokemon.attacks:
        pokemon_info += f"\n- {attack}"
    # Information label
    if use_pokeathlon:
        info = (
            f"Mariomon Infos have been Copied to your Clipboard! \n"
            f"Now simply paste this text into Teambuilder on Pokeathlon ({POKEATHLON_URL}). \n"
            "Note: Use [Gen 9] Mariomon Custom Game (Challenge-Only) for mixed Pokémon + Mariomon battles, "
            "or [Gen 9] Super Mariomon for Mariomon-only."
        )
    else:
        info = "Pokemon Infos have been Copied to your Clipboard! \nNow simply paste this text into Teambuilder in PokemonShowdown. \nNote: Fight in the [Gen 9] Anything Goes - Battle Mode"
        info += f"\n Your Pokemon is considered Tier: {search_pokedex(main_pokemon.name.lower(), 'tier')} in PokemonShowdown"
    # Create labels to display the text
    label = QLabel(pokemon_info)
    info_label = QLabel(info)

    # Align labels
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)  # Align center
    info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)  # Align center

    # Create a layout and add the labels
    layout = QVBoxLayout()
    layout.addWidget(info_label)
    layout.addWidget(label)
    if use_pokeathlon:
        open_pokeathlon_btn = QPushButton("Open Pokeathlon")
        open_pokeathlon_btn.clicked.connect(open_pokeathlon)
        layout.addWidget(open_pokeathlon_btn)

    # Set the layout for the main window
    window.setLayout(layout)

    # Copy text to clipboard in Anki
    mw.app.clipboard().setText(pokemon_info)

    # Show the window
    window.show()

POKEMON_INFO_FORMAT = """{}{}
Ability: {}
Level: {}
Type: {}
EVs: {} HP / {} Atk / {} Def / {} SpA / {} SpD / {} Spe
IVs: {} HP / {} Atk / {} Def / {} SpA / {} SpD / {} Spe
"""

def export_all_pkmn_showdown():
    # Create a main window
    export_window = QDialog()
    db_obj = getattr(services, "db", None) or getattr(mw, "ankimon_db", None)

    # Get all pokemon data
    pokemon_info_complete_text = ""
    try:
        captured_pokemon_data = (db_obj or mw.ankimon_db).get_all_pokemon() or []
        has_mariomon = (
            is_main_mariomon(main_pokemon=main_pokemon, db=db_obj)
            or has_mariomon_in_team(db=db_obj)
            or any(_is_mariomon_id((p or {}).get("id")) for p in captured_pokemon_data)
        )
        has_pokemon = any(not _is_mariomon_id((p or {}).get("id")) for p in captured_pokemon_data)
        use_pokeathlon = has_mariomon

        if use_pokeathlon:
            export_window.setWindowTitle("Export All Ankimon to Pokeathlon")
            if has_pokemon:
                info = (
                    f"Ankimon Infos have been Copied to your Clipboard! \n"
                    f"Now simply paste this text into Teambuilder on Pokeathlon ({POKEATHLON_URL}). \n"
                    "Note: Fight in [Gen 9] Mariomon Custom Game (Challenge-Only) to use both Pokémon and Mariomon together."
                )
            else:
                info = (
                    f"Ankimon Infos have been Copied to your Clipboard! \n"
                    f"Now simply paste this text into Teambuilder on Pokeathlon ({POKEATHLON_URL}). \n"
                    "Note: Fight in [Gen 9] Super Mariomon (or [Gen 9] Mariomon Custom Game for custom sets)."
                )
        else:
            info = "Pokemon Infos have been Copied to your Clipboard! \nNow simply paste this text into Teambuilder in PokemonShowdown. \nNote: Fight in the [Gen 7] Anything Goes - Battle Mode"

        info_label = QLabel(info)
        info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout = QVBoxLayout()
        layout.addWidget(info_label)
        error_code_input = QLineEdit()
        error_code_input.setPlaceholderText("Enter Error Code")
        save_button = QPushButton("Fix Pokemon Export Code")
        layout.addWidget(error_code_input)
        layout.addWidget(save_button)

        # Check if there are any captured Pokémon
        if captured_pokemon_data:
            for pokemon in captured_pokemon_data:
                pokemon_level = pokemon['level']
                pokemon_ability = pokemon['ability']
                pokemon_type = pokemon['type']
                pokemon_type_text = ' '.join(t.capitalize() for t in pokemon_type)
                pokemon_attacks = pokemon['attacks']
                pokemon_ev = pokemon['ev']
                pokemon_iv = pokemon['iv']
                species_label = _export_species_name(pokemon['name'], pokemon.get('id'))

                if pokemon["nickname"]:
                    pokemon_name_and_nickname = f"{pokemon['nickname']} ({species_label})"
                else:
                    pokemon_name_and_nickname = f"{species_label}"

                if pokemon["gender"] in ["M", "F"]:
                    exported_gender = f" ({pokemon['gender']})"
                else:
                    exported_gender = ""

                pokemon_info = POKEMON_INFO_FORMAT.format(
                    pokemon_name_and_nickname,
                    exported_gender,
                    pokemon_ability.capitalize(),
                    pokemon_level,
                    pokemon_type_text,
                    pokemon_ev["hp"],
                    pokemon_ev["atk"],
                    pokemon_ev["def"],
                    pokemon_ev["spa"],
                    pokemon_ev["spd"],
                    pokemon_ev["spe"],
                    pokemon_iv["hp"],
                    pokemon_iv["atk"],
                    pokemon_iv["def"],
                    pokemon_iv["spa"],
                    pokemon_iv["spd"],
                    pokemon_iv["spe"]
                )
                for attack in pokemon_attacks:
                    pokemon_info += f"- {attack}\n"
                pokemon_info += "\n"
                pokemon_info_complete_text += pokemon_info

            # Copy text to clipboard in Anki
            mw.app.clipboard().setText(pokemon_info_complete_text)

        save_button.clicked.connect(lambda: save_error_code(error_code_input.text(), logger=logger))
        if use_pokeathlon:
            open_pokeathlon_btn = QPushButton("Open Pokeathlon")
            open_pokeathlon_btn.clicked.connect(open_pokeathlon)
            layout.addWidget(open_pokeathlon_btn)

        # Set the layout for the main window
        export_window.setLayout(layout)

        export_window.exec()
    except Exception as e:
        show_warning_with_traceback(exception=e, message="An error occurred:")

def flex_pokemon_collection():
    # Create a main window
    export_window = QDialog()
    db_obj = getattr(services, "db", None) or getattr(mw, "ankimon_db", None)

    # Get all pokemon data
    pokemon_info_complete_text = ""
    try:
        captured_pokemon_data = (db_obj or mw.ankimon_db).get_all_pokemon() or []
        has_mariomon = (
            has_any_mariomon_captured(main_pokemon=main_pokemon, db=db_obj)
            or any(_is_mariomon_id((p or {}).get("id")) for p in captured_pokemon_data)
        )
        subject = "Ankimon" if has_mariomon else "Pokemon"

        # Information label
        info = (
            f"{subject} Infos have been Copied to your Clipboard! \nNow simply paste this text into https://pokepast.es/.\n"
            "After pasting the infos in your clipboard and submitting the needed infos on the right,\n"
            " you will receive a link to send friends to flex."
        )
        info_label = QLabel(info)
        info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QVBoxLayout()
        layout.addWidget(info_label)

        # Check if there are any captured Pokémon
        if captured_pokemon_data:
            for pokemon in captured_pokemon_data:
                pokemon_level = pokemon['level']
                pokemon_ability = pokemon['ability']
                pokemon_type = pokemon['type']
                pokemon_type_text = ' '.join(t.capitalize() for t in pokemon_type)
                pokemon_attacks = pokemon['attacks']
                pokemon_ev = pokemon['ev']
                pokemon_iv = pokemon['iv']
                species_label = _export_species_name(pokemon['name'], pokemon.get('id'))

                if pokemon["nickname"]:
                    pokemon_name_and_nickname = f"{pokemon['nickname']} ({species_label})"
                else:
                    pokemon_name_and_nickname = f"{species_label}"

                if pokemon["gender"] in ["M", "F"]:
                    exported_gender = f" ({pokemon['gender']})"
                else:
                    exported_gender = ""

                pokemon_info = POKEMON_INFO_FORMAT.format(
                    pokemon_name_and_nickname,
                    exported_gender,
                    pokemon_ability.capitalize(),
                    pokemon_level,
                    pokemon_type_text,
                    pokemon_ev["hp"],
                    pokemon_ev["atk"],
                    pokemon_ev["def"],
                    pokemon_ev["spa"],
                    pokemon_ev["spd"],
                    pokemon_ev["spe"],
                    pokemon_iv["hp"],
                    pokemon_iv["atk"],
                    pokemon_iv["def"],
                    pokemon_iv["spa"],
                    pokemon_iv["spd"],
                    pokemon_iv["spe"]
                )
                for attack in pokemon_attacks:
                    pokemon_info += f"- {attack}\n"
                pokemon_info += "\n"
                pokemon_info_complete_text += pokemon_info

            # Copy text to clipboard in Anki
            mw.app.clipboard().setText(pokemon_info_complete_text)
        # Set the layout for the main window
        open_browser_for_pokepaste = QPushButton("Open Pokepaste")
        open_browser_for_pokepaste.clicked.connect(open_browser_window)
        layout.addWidget(open_browser_for_pokepaste)

        export_window.setLayout(layout)

        export_window.exec()
    except Exception as e:
        show_warning_with_traceback(exception=e, message="An error occurred:")
