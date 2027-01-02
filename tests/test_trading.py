"""The rules of a trade: the codes, the passwords and the Pokémon that arrives.

The trade view and the swap: test_trade_desk.py. What a locked gift is: test_gift_lock.py.
What Bottle Caps do: test_ivs.py.
"""

import pytest

from Ankimon.business import calculate_cp_from_dict
from Ankimon.functions.pokedex_functions import _load_pokedex_cache, search_pokedex
from Ankimon.functions.trading import (
    LATER_SPECIES,
    MAX_EVS,
    STATS,
    TradeProblem,
    find_code,
    find_password,
    passwords,
    read_code,
    received_pokemon,
    split_code,
    trade_code,
    old_format,
    why_not_old_format,
)
from Ankimon.pyobj.pokemon_obj import PokemonObject

PIKACHU = "-200,25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33"
EEVEE = "-200,133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98"
LOCKED = PIKACHU.replace("-200,", "-201,50,")
# Bottle Caps trained Attack and Speed.
TRAINED = PIKACHU.replace("-200,", "-202,34,0,")
TRAINED_AND_LOCKED = PIKACHU.replace("-200,", "-202,34,50,")
# From Ankimon 2.03 or older: without a version and a nature
OLD_PIKACHU = "25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,33"
OLD_EEVEE = "133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,33,39,45,98"
OLD_EEVEE_WITHOUT_MOVES = "133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,"
PASSWORD = "41da68396557ac3036cb6a24346382e502"


def pikachu(**fields):
    return {
        "id": 25,
        "name": "pikachu",
        "level": 20,
        "gender": "M",
        "shiny": False,
        "ev": dict.fromkeys(STATS, 0),
        "iv": dict.fromkeys(STATS, 31),
        "nature": "serious",
        "attacks": ["tackle"],
        **fields,
    }


def eevee(**numbers):
    """The code of an Eevee with other numbers. They have the names of ``Offer``."""
    fields = {
        "species": 133,
        "level": 30,
        "gender": 0,
        "shiny": 0,
        "evs": [0] * 6,
        "ivs": [31] * 6,
        "nature": 12,
        "moves": [33],
        **numbers,
    }
    parts = [part if isinstance(part, list) else [part] for part in fields.values()]
    return ",".join(str(number) for part in ([-200], *parts) for number in part)


def received(code):
    return received_pokemon(read_code(find_code(code)))


# ---------------- What may never change ----------------
@pytest.mark.parametrize(
    "mine, theirs, my_password, their_password",
    [
        (PIKACHU, EEVEE, "fb2ebf0cdc12891b7186457a16b2497102", PASSWORD),
        (
            LOCKED,
            EEVEE,
            "9defab1c72c6b90a47f24ba99170d10c03",
            "0820d0e85c3bfeaed902049d16a6c39e03",
        ),
        (
            TRAINED,
            EEVEE,
            "23a6ee673c12936d31aad8153b36fc2804",
            "04330ec417ffd84157e0c608e19f375604",
        ),
        (
            TRAINED_AND_LOCKED,
            EEVEE,
            "cc5357b2c838b3c2f31a9c7dd4a30c6004",
            "754711527e20e316647076702ae71e3c04",
        ),
        (
            TRAINED,
            EEVEE.replace("-200,", "-201,50,"),
            "4e7cb63657fc093a965ca51059ab303204",
            "d11ffaad1d82ad40d501feb8c93de7cd04",
        ),
        # Made from the numbers, although one of the codes has no start
        (
            OLD_EEVEE,
            TRAINED,
            "04330ec417ffd84157e0c608e19f375604",
            "23a6ee673c12936d31aad8153b36fc2804",
        ),
        (
            OLD_EEVEE,
            LOCKED,
            "0820d0e85c3bfeaed902049d16a6c39e03",
            "9defab1c72c6b90a47f24ba99170d10c03",
        ),
        (
            OLD_PIKACHU,
            OLD_EEVEE,
            "e170cd89d9c1b5ad84ff0f4c8472d46402",
            "726378d7dc160dbe7e41b1ee3bf01d0f02",
        ),
        (
            OLD_PIKACHU,
            OLD_EEVEE_WITHOUT_MOVES,
            "b1f51560e190eb2280917fe73044703902",
            "ee475565c6c7f51f752f72c925017ccb02",
        ),
    ],
)
def test_passwords_never_change(mine, theirs, my_password, their_password):
    """Players on other versions work them out on their own. Without training, these are
    the ones of 2.9.2."""
    mine, theirs = read_code(mine), read_code(theirs)
    assert passwords(mine, theirs) == (my_password, their_password)
    assert passwords(theirs, mine) == (their_password, my_password)


@pytest.mark.parametrize(
    "fields, code, old_code",
    [
        ({}, PIKACHU, OLD_PIKACHU),
        ({"unlock_level": 50}, LOCKED, None),
        ({"hyper_trained": ["spe", "atk"]}, TRAINED, None),
        ({"hyper_trained": ["atk", "spe"], "unlock_level": 50}, TRAINED_AND_LOCKED, None),
        ({"hyper_trained": []}, PIKACHU, OLD_PIKACHU),
        (
            {"gender": "F", "shiny": True, "nature": "Hardy", "attacks": ["swift"]},
            "-200,25,20,1,1,0,0,0,0,0,0,31,31,31,31,31,31,0,129",
            "25,20,1,1,0,0,0,0,0,0,31,31,31,31,31,31,129",
        ),
        # What the save doesn't know
        (
            {"gender": None, "nature": "", "attacks": ["missing move"]},
            "-200,25,20,2,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33",
            "25,20,2,0,0,0,0,0,0,0,31,31,31,31,31,31,33",
        ),
    ],
)
def test_codes_never_change(fields, code, old_code):
    assert trade_code(pikachu(**fields)) == code
    if old_code:
        assert old_format(read_code(code)) == old_code


def test_a_code_comes_back_as_the_same_numbers():
    offer = read_code(LOCKED)
    assert (offer.species, offer.level, offer.lock, offer.nature) == (25, 20, 50, 12)
    assert (offer.gender, offer.shiny, offer.moves) == (0, 0, (33,))
    assert offer.evs == (0,) * 6 and offer.ivs == (31,) * 6
    assert offer.versioned and not read_code(OLD_PIKACHU).versioned
    assert split_code(LOCKED) == (PIKACHU, 50, 0)
    assert split_code(PIKACHU) == (PIKACHU, 0, 0)
    assert split_code(TRAINED) == (PIKACHU, 0, 34)
    assert split_code(TRAINED_AND_LOCKED) == (PIKACHU, 50, 34)
    both = read_code(TRAINED_AND_LOCKED)
    assert (both.species, both.lock, both.training) == (25, 50, 34) and both.versioned


# ---------------- The own Pokémon ----------------
def test_evs_and_ivs_count_by_name_and_not_by_their_order_in_the_save():
    evs, ivs = dict(zip(STATS, (1, 2, 3, 4, 5, 6))), dict(zip(STATS, range(11, 17)))
    code = "-200,25,20,0,0,1,2,3,4,5,6,11,12,13,14,15,16,12,33"
    backwards = {
        "ev": dict(reversed(list(evs.items()))),
        "iv": dict(reversed(list(ivs.items()))),
    }
    assert trade_code(pikachu(ev=evs, iv=ivs)) == code
    assert trade_code(pikachu(**backwards)) == code
    # One that is missing used to move all the others.
    del evs["def"]
    assert read_code(trade_code(pikachu(ev=evs))).evs == (1, 2, 0, 4, 5, 6)


@pytest.mark.parametrize("old", [False, True])
@pytest.mark.parametrize(
    "attacks",
    [
        ["nihillight", "heatcrash", "kingsshield"],
        ["Nihil Light", "Heat Crash", "King's Shield"],
    ],
)
def test_moves_are_found_by_key_and_by_name(old, attacks):
    offer = read_code(trade_code(pikachu(attacks=attacks)))
    offer = read_code(old_format(offer)) if old else offer
    assert offer.moves == (920, 535, 588)
    assert offer.canonical.endswith(",920,535,588,33")
    moves = received_pokemon(offer)["attacks"]
    assert moves == ["nihillight", "heatcrash", "kingsshield"]


@pytest.mark.parametrize("old", [False, True])
def test_a_pokemon_without_moves_can_be_traded(old):
    """Its code ended in a comma, and the trade failed after the passwords."""
    code = trade_code(pikachu(attacks=[]))
    code = old_format(read_code(code)) if old else code
    assert not code.endswith(",")
    for text in (code, f"{code},"):
        offer = read_code(find_code(text))
        assert offer.moves == () and offer.canonical.endswith(",12,33,33,33,33")
        assert received_pokemon(offer)["attacks"], "It learns some of its species."


def test_a_partner_with_an_old_version_can_not_get_every_pokemon():
    """Their trade would fail after this player's is done."""

    def reason(**fields):
        return why_not_old_format(read_code(trade_code(pikachu(**fields))), "Buzz")

    assert reason() == ""
    why = reason(unlock_level=50)
    assert why == (
        "Your partner's code is too old for a locked Pokémon. Ask them to update, or to "
        "turn off Legacy Mode."
    )
    assert reason(hyper_trained=["atk"]) == (
        "Your partner's code is too old for a Pokémon with Bottle Cap training. Ask them to "
        "update."
    )
    # Up to 2.9.2 it doesn't help to turn off Legacy Mode, whatever else there is.
    assert reason(hyper_trained=["atk"], unlock_level=50) == reason(hyper_trained=["atk"])
    for form in (10091, 10181, 20001):  # Alolan Rattata, Zygarde 10%, a cloak of Burmy
        assert reason(id=form).startswith("Your partner's code is too old for Buzz.")


# ---------------- The code of the partner ----------------
@pytest.mark.parametrize(
    "numbers",
    [
        {"species": 0},
        {"species": -5},
        {"level": 0},
        {"level": -1},
        {"gender": 4},
        {"gender": -1},
        {"shiny": 2},
        {"evs": [256, 0, 0, 0, 0, 0]},
        {"evs": [0, 0, 0, 0, 0, -1]},
        {"ivs": [33, 0, 0, 0, 0, 0]},
        {"ivs": [0, 0, 0, 0, 0, -4]},
        {"nature": 25},
        {"nature": -1},
        {"moves": [33, 39, 45, 98, 14]},
    ],
    ids=str,
)
def test_impossible_numbers_are_refused(numbers):
    with pytest.raises(TradeProblem, match="No Pokémon can be like the one"):
        read_code(eevee(**numbers))


@pytest.mark.parametrize("level", ["0", "1000", "-5", "x", ""])
def test_a_lock_that_cannot_be_is_refused(level):
    code = LOCKED.replace("50", level, 1)
    assert split_code(code) == (code, 0, 0)
    with pytest.raises(TradeProblem):
        read_code(code)


@pytest.mark.parametrize(
    "start", ["0,0", "64,0", "-1,0", "x,0", ",0", "34,1000", "34,-1", "34,x", "34,"]
)
def test_training_that_cannot_be_is_refused(start):
    code = PIKACHU.replace("-200,", f"-202,{start},")
    assert split_code(code) == (code, 0, 0)
    with pytest.raises(TradeProblem):
        read_code(code)


@pytest.mark.parametrize(
    "code, why",
    [
        (PIKACHU.rsplit(",", 2)[0], "Some of this code is missing."),  # No nature
        (LOCKED.rsplit(",", 2)[0], "Some of this code is missing."),
        (TRAINED.rsplit(",", 2)[0], "Some of this code is missing."),
        (OLD_PIKACHU.rsplit(",", 2)[0], "Some of this code is missing."),
        (f"{PIKACHU},Tackle", "That isn't a trade code."),
        (eevee(species=99999), "Your Ankimon doesn't know this Pokémon."),
    ],
)
def test_a_code_that_cannot_be_read_says_why(code, why):
    with pytest.raises(TradeProblem, match=why):
        read_code(code)


def test_levels_over_100_need_the_setting():
    assert read_code(eevee(level=100)).level == 100
    with pytest.raises(TradeProblem, match="Lv 101.*turn on Remove Level Cap"):
        read_code(eevee(level=101))
    assert read_code(eevee(level=101), high_levels=True).level == 101


def test_no_setting_allows_a_level_that_the_pc_can_not_show():
    with pytest.raises(TradeProblem):
        read_code(eevee(level=10**12), high_levels=True)


def test_what_older_versions_gave_out_is_cut_off():
    """They had IVs from 1 to 32 and EVs up to 255. That is not the player's fault."""
    offer = read_code(eevee(ivs=[32, 1, 32, 1, 0, 31], evs=[255, 0, 0, 0, 0, 0]))
    pokemon = received_pokemon(offer)
    assert list(pokemon["iv"].values()) == [31, 1, 31, 1, 0, 31]
    assert list(pokemon["ev"].values()) == [252, 0, 0, 0, 0, 0]
    evs = received(eevee(evs=[255] * 6))["ev"]
    assert list(evs.values()) == [252, 252, 6, 0, 0, 0] and sum(evs.values()) == MAX_EVS

    # The own code already says what the partner gets.
    old = pikachu(iv=dict.fromkeys(STATS, 32), ev=dict.fromkeys(STATS, 255))
    code = "-200,25,20,0,0,252,252,6,0,0,0,31,31,31,31,31,31,12,33"
    assert trade_code(old) == code


# ---------------- Codes and passwords in a chat ----------------
@pytest.mark.parametrize("code", [PIKACHU, EEVEE, LOCKED, TRAINED, OLD_EEVEE])
@pytest.mark.parametrize(
    "message",
    [
        "{}",
        "  {}\n",
        "`{}`",
        "```\n{}\n```",
        "Here is my code: {} thanks!",
        "code:{}, and now you",
        "My Lv 30 one for your Lv 20 one\n{}.",
        "<{}>",
    ],
)
def test_a_code_is_found_in_a_message(message, code):
    assert find_code(message.format(code)) == code


@pytest.mark.parametrize("code", [PIKACHU, LOCKED, TRAINED, OLD_EEVEE])
@pytest.mark.parametrize("line_break", [",\n", "\n,", ",\r\n", " , "])
def test_a_code_in_several_lines_is_one_code(code, line_break):
    start, end = code.split(",31,", 1)
    assert find_code(f"Mine:\n{start}{line_break}31,{end}\nOK?") == code
    assert find_code(code.replace(",", line_break)) == code


@pytest.mark.parametrize(
    "text", ["", "hello", "1,2,3", "25/12/2026, 10:30", PASSWORD, None, "9" * 30000]
)
def test_other_text_has_no_code(text):
    assert find_code(text) == ""


def test_only_an_old_code_without_moves_keeps_its_last_comma():
    """It counts for the password. After another code, it belongs to the sentence."""
    assert find_code(f"{OLD_EEVEE_WITHOUT_MOVES} ok") == OLD_EEVEE_WITHOUT_MOVES
    assert find_code(f"{OLD_EEVEE}, ok") == OLD_EEVEE
    assert find_code(f"{PIKACHU}, ok") == PIKACHU
    assert find_code(f"{TRAINED}, ok") == TRAINED


@pytest.mark.parametrize(
    "message",
    [
        "{}",
        " {}\n",
        "`{}`",
        "```\n{}\n```",
        "**{}**",
        "Password: {}.",
        "My password:\n{}\nbye",
    ],
)
def test_a_password_is_found_in_a_message(message):
    assert find_password(message.format(PASSWORD)) == PASSWORD
    assert find_password(message.format(PASSWORD.upper())) == PASSWORD


@pytest.mark.parametrize(
    "text", ["", "hello", EEVEE, PASSWORD[:-1], PASSWORD + "0", f"x{PASSWORD}", None]
)
def test_other_text_has_no_password(text):
    assert find_password(text) == ""


@pytest.mark.parametrize("between", ["\n", " ", "\nPassword: ", "` and `"])
def test_both_are_found_in_one_message(between):
    for message in (f"{EEVEE}{between}{PASSWORD}", f"{PASSWORD}{between}{EEVEE}"):
        assert (find_code(message), find_password(message)) == (EEVEE, PASSWORD)


@pytest.mark.parametrize("between", [", ", ",\n"])
def test_a_password_after_a_comma_is_not_part_of_the_code(between):
    assert find_code(f"{EEVEE}{between}{PASSWORD}") == EEVEE


# ---------------- The Pokémon that arrives ----------------
def test_the_new_pokemon_is_complete():
    pokemon = received(eevee(gender=1, shiny=1, nature=0, moves=[33, 39, 45, 98]))
    assert (pokemon["id"], pokemon["name"], pokemon["level"]) == (133, "eevee", 30)
    assert pokemon["gender"] == "F" and pokemon["shiny"] is True
    assert pokemon["nature"] == "hardy"
    assert pokemon["attacks"] == ["tackle", "tailwhip", "growl", "quickattack"]
    # Without these, it had a base stat of 1 everywhere until the next start.
    assert pokemon["base_stats"] == search_pokedex("eevee", "baseStats")
    assert pokemon["ability"] in ("Run Away", "Adaptability")  # Not the hidden one
    assert pokemon["type"] == ["Normal"] and pokemon["tier"] == "Normal"
    assert pokemon["captured_date"] and "capture_date" not in pokemon
    # Without these, switching to it could copy them from the active Pokémon.
    assert pokemon["held_item"] is None and pokemon["is_favorite"] is False
    # A code has no place for these.
    assert pokemon["nickname"] == "" and pokemon["xp"] == pokemon["friendship"] == 0
    assert not {"gift_id", "gift_from", "unlock_level", "hyper_trained"} & set(pokemon)

    in_battle = PokemonObject.from_dict(pokemon)
    assert in_battle.max_hp == in_battle.current_hp == pokemon["current_hp"] == 82
    assert received(EEVEE)["individual_id"] != pokemon["individual_id"]


def test_the_lock_comes_along():
    assert received(LOCKED)["unlock_level"] == 50


def test_what_bottle_caps_trained_comes_along():
    """With the IVs that it was caught with, as for its first owner."""
    untrained = "-200,25,20,0,0,0,0,0,0,0,0,9,8,7,6,5,4,12,33"
    record = received(untrained.replace("-200,", "-202,35,0,"))
    assert record["hyper_trained"] == ["hp", "atk", "spe"]
    assert list(record["iv"].values()) == [9, 8, 7, 6, 5, 4]
    assert "unlock_level" not in record
    # Its HP is full, and it is as strong as one that was caught with 31 in these.
    in_battle = PokemonObject.from_dict(record)
    assert in_battle.current_hp == in_battle.max_hp > received(untrained)["current_hp"]
    perfect = {**record, "iv": {**record["iv"], "hp": 31, "atk": 31, "spe": 31}}
    del perfect["hyper_trained"]
    assert calculate_cp_from_dict(record) == calculate_cp_from_dict(perfect)
    # It can go on to a third player.
    assert read_code(trade_code(record)).training == 35
    both = received(TRAINED_AND_LOCKED)
    assert (both["unlock_level"], both["hyper_trained"]) == (50, ["atk", "spe"])


def test_only_a_move_that_is_unknown_here_is_left_out():
    moves = received(eevee(moves=[9999, 33, 98]))["attacks"]
    assert moves == ["tackle", "quickattack"]
    assert received(eevee(moves=[9999]))["attacks"], "It learns some of its species."


@pytest.mark.parametrize("number, gender", [(0, "M"), (1, "F"), (2, "N"), (3, "N")])
def test_an_unknown_gender_is_none(number, gender):
    """Older versions sent 3 for it, and saved "N/A"."""
    assert received(eevee(gender=number))["gender"] == gender


def test_every_species_and_form_arrives_as_itself():
    """Zygarde 10% became Zygarde 50%, because its name was saved as it is shown."""
    numbers = {data["actual_id"] for data in _load_pokedex_cache().values()}
    assert len(numbers) > 1300 and {10181, 20001} <= numbers
    for number in numbers:
        pokemon = received(eevee(species=number))
        assert search_pokedex(pokemon["name"], "actual_id") == number
        assert pokemon["base_stats"] == search_pokedex(pokemon["name"], "baseStats")


@pytest.mark.parametrize(
    "species, tier",
    [
        (133, "Normal"),
        (150, "Legendary"),
        (10196, "Gmax"),
        (10034, "Mega"),
    ],
)
def test_the_pc_finds_it_by_its_tier(species, tier):
    assert received(eevee(species=species))["tier"] == tier


def test_shedinja_has_one_hp():
    """Any other species has the usual formula (#1109)."""
    numbers = {"level": 33, "ivs": [12, 0, 0, 0, 0, 0]}
    shedinja = received(eevee(species=292, evs=[252, 0, 0, 0, 0, 0], **numbers))
    assert shedinja["current_hp"] == PokemonObject.from_dict(shedinja).max_hp == 1
    assert received(eevee(species=291, **numbers))["current_hp"] == 87  # Ninjask


@pytest.mark.parametrize("code", [PIKACHU, LOCKED, TRAINED])
@pytest.mark.parametrize("message", ["Lv 30, {}", "{}thanks", "2,{} ok"])
def test_words_and_numbers_beside_a_code_are_not_part_of_it(message, code):
    assert find_code(message.format(code)) == code


def test_a_species_number_can_not_be_endless():
    with pytest.raises(TradeProblem, match="No Pokémon can be like"):
        read_code(PIKACHU.replace("-200,25", "-200,1" + "0" * 400))


@pytest.mark.parametrize("species", sorted(LATER_SPECIES))
def test_a_form_that_older_versions_do_not_have_is_refused_by_them(species):
    """Up to 2.7.1 they noticed it after the passwords, and this player had lost it."""
    code = trade_code(pikachu(id=species))
    assert code.startswith(f"-201,1,{species},")
    offer = read_code(code)
    assert passwords(offer, read_code(PIKACHU))[0].endswith("03")
    # It is no gift, so nobody has to wait for it.
    assert "unlock_level" not in received_pokemon(offer)
    locked = read_code(trade_code(pikachu(id=species, unlock_level=50)))
    assert received_pokemon(locked)["unlock_level"] == 50
    # They refuse training, too, so this one needs no mark.
    trained = trade_code(pikachu(id=species, hyper_trained=["atk"]))
    assert trained.startswith(f"-202,2,0,{species},")
    assert received(trained)["hyper_trained"] == ["atk"]
