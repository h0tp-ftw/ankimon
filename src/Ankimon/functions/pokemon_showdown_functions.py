import json

from aqt import mw
from aqt.qt import QDialog, QLabel, Qt, QVBoxLayout
from PyQt6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout, QLineEdit

from ..functions.gui_functions import set_window_icon
from ..functions.ivs import counted_ivs
from ..functions.pokedex_functions import search_pokedex
from ..functions.url_functions import open_browser_window

from ..utils import save_error_code

from ..singletons import main_pokemon, logger
from ..services import services
from ..pyobj.error_handler import show_warning_with_traceback

SHOWDOWN_DIALOG_OBJECT_NAME = "AnkimonShowdownExportDialog"
SHOWDOWN_FORMAT = "[Gen 9] Anything Goes"
_EV_STATS = ("hp", "atk", "def", "spa", "spd", "spe")


def _export_evs(ev):
    """Return a copy of EVs for Showdown text, adding 1 HP EV if total EVs is 0."""
    exported = dict(ev)
    if sum(exported[stat] for stat in _EV_STATS) == 0:
        exported["hp"] = 1
    return exported


def export_to_pkmn_showdown():
    if mw is not None:
        for existing in mw.findChildren(QDialog, SHOWDOWN_DIALOG_OBJECT_NAME):
            existing.close()
            existing.deleteLater()

    # Create a main window
    window = QDialog(mw)
    window.setObjectName(SHOWDOWN_DIALOG_OBJECT_NAME)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    set_window_icon(window)
    window.setWindowTitle("Export Pokemon to Pkmn Showdown")

    pokemon_type_text = " ".join(t.capitalize() for t in main_pokemon.type)
    exported_ev = _export_evs(main_pokemon.ev)
    exported_iv = counted_ivs(main_pokemon)

    # Format the Pokemon info
    pokemon_info = "{} ({})\nAbility: {}\nLevel: {}\nType: {}\nEVs: {} HP / {} Atk / {} Def / {} SpA / {} SpD / {} Spe\nIVs: {} HP / {} Atk / {} Def / {} SpA / {} SpD / {} Spe ".format(
        main_pokemon.name,
        main_pokemon.gender,
        main_pokemon.ability,
        main_pokemon.level,
        pokemon_type_text,
        exported_ev["hp"],
        exported_ev["atk"],
        exported_ev["def"],
        exported_ev["spa"],
        exported_ev["spd"],
        exported_ev["spe"],
        exported_iv["hp"],
        exported_iv["atk"],
        exported_iv["def"],
        exported_iv["spa"],
        exported_iv["spd"],
        exported_iv["spe"],
    )
    for attack in main_pokemon.attacks:
        pokemon_info += f"\n- {attack}"
    # Information label
    info = (
        "Pokemon Infos have been Copied to your Clipboard! \n"
        "Now simply paste this text into Teambuilder in PokemonShowdown. \n"
        f"Note: Fight in the {SHOWDOWN_FORMAT} - Battle Mode"
    )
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
    set_window_icon(export_window)
    export_window.setWindowTitle("Ankimon")

    # Information label
    info = (
        "Pokemon Infos have been Copied to your Clipboard! \n"
        "Now simply paste this text into Teambuilder in PokemonShowdown. \n"
        f"Note: Fight in the {SHOWDOWN_FORMAT} - Battle Mode"
    )
    info_label = QLabel(info)
    info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    # Build the dialog once, even for an empty collection.
    error_hint_label = QLabel(
        "If Showdown rejects a Pokémon, paste its validation message below:"
    )
    error_hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    error_code_input = QLineEdit()
    error_code_input.setPlaceholderText("Paste Showdown validation error")
    save_button = QPushButton("Suggest a generation")
    layout = QVBoxLayout()
    layout.addWidget(info_label)
    layout.addWidget(error_hint_label)
    layout.addWidget(error_code_input)
    layout.addWidget(save_button)

    # Get all pokemon data
    pokemon_info_complete_text = ""
    try:
        captured_pokemon_data = services.db.get_all_pokemon()

        # Check if there are any captured Pokémon
        if captured_pokemon_data:
            # Counter for tracking the column position
            column = 0
            row = 0
            for pokemon in captured_pokemon_data:
                pokemon_level = pokemon["level"]
                pokemon_ability = pokemon["ability"]
                pokemon_type = pokemon["type"]
                pokemon_type_text = " ".join(t.capitalize() for t in pokemon_type)
                pokemon_attacks = pokemon["attacks"]
                pokemon_ev = _export_evs(pokemon["ev"])
                pokemon_iv = counted_ivs(pokemon)

                if pokemon["nickname"]:
                    pokemon_name_and_nickname = (
                        f"{pokemon['nickname']} ({pokemon['name']})"
                    )
                else:
                    pokemon_name_and_nickname = f"{pokemon['name']}"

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
                    pokemon_iv["spe"],
                )
                for attack in pokemon_attacks:
                    pokemon_info += f"- {attack}\n"
                pokemon_info += "\n"
                pokemon_info_complete_text += pokemon_info

            mw.app.clipboard().setText(pokemon_info_complete_text)

        save_button.clicked.connect(
            lambda: save_error_code(error_code_input.text(), logger=logger)
        )

        # Set the layout for the main window
        export_window.setLayout(layout)

        export_window.exec()
    except Exception as e:
        show_warning_with_traceback(exception=e, message="An error occurred:")


def flex_pokemon_collection():
    # Create a main window
    export_window = QDialog()
    set_window_icon(export_window)
    export_window.setWindowTitle("Ankimon")

    # Information label
    info = "Pokemon Infos have been Copied to your Clipboard! \nNow simply paste this text into https://pokepast.es/.\nAfter pasting the infos in your clipboard and submitting the needed infos on the right,\n you will receive a link to send friends to flex."
    info_label = QLabel(info)
    layout = QVBoxLayout()
    layout.addWidget(info_label)

    # Get all pokemon data
    pokemon_info_complete_text = ""
    try:
        captured_pokemon_data = services.db.get_all_pokemon()

        # Check if there are any captured Pokémon
        if captured_pokemon_data:
            # Counter for tracking the column position
            column = 0
            row = 0
            for pokemon in captured_pokemon_data:
                pokemon_level = pokemon["level"]
                pokemon_ability = pokemon["ability"]
                pokemon_type = pokemon["type"]
                pokemon_type_text = " ".join(t.capitalize() for t in pokemon_type)
                pokemon_attacks = pokemon["attacks"]
                pokemon_ev = pokemon["ev"]
                pokemon_iv = counted_ivs(pokemon)

                if pokemon["nickname"]:
                    pokemon_name_and_nickname = (
                        f"{pokemon['nickname']} ({pokemon['name']})"
                    )
                else:
                    pokemon_name_and_nickname = f"{pokemon['name']}"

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
                    pokemon_iv["spe"],
                )
                for attack in pokemon_attacks:
                    pokemon_info += f"- {attack}\n"
                pokemon_info += "\n"
                pokemon_info_complete_text += pokemon_info

                # Create labels to display the text
                # label = QLabel(pokemon_info_complete_text)
                # Align labels
                # label.setAlignment(Qt.AlignmentFlag.AlignCenter)  # Align center
                info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)  # Align center

                # Create a layout and add the labels, input field, and button
                layout = QVBoxLayout()
                layout.addWidget(info_label)
                # layout.addWidget(label)

                # Copy text to clipboard in Anki
                mw.app.clipboard().setText(pokemon_info_complete_text)
        # save_button.clicked.connect(lambda: save_error_code(error_code_input.text()))
        # Set the layout for the main window
        open_browser_for_pokepaste = QPushButton("Open Pokepaste")
        open_browser_for_pokepaste.clicked.connect(open_browser_window)
        layout.addWidget(open_browser_for_pokepaste)

        export_window.setLayout(layout)

        export_window.exec()
    except Exception as e:
        show_warning_with_traceback(exception=e, message="An error occurred:")
