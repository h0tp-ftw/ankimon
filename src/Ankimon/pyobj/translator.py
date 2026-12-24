import json
from ..resources import (
    lang_path_de,
    lang_path_ch,
    lang_path_en,
    lang_path_fr,
    lang_path_jp,
    lang_path_sp,
    lang_path_kr,
    lang_path_it,
    lang_path_cz,
    lang_path_po,
    lang_path_es_latam,
)

LANG_PATHS = {
    "de": lang_path_de,
    "ch": lang_path_ch,
    "en": lang_path_en,
    "fr": lang_path_fr,
    "jp": lang_path_jp,
    "sp": lang_path_sp,
    "kr": lang_path_kr,
    "it": lang_path_it,
    "cz": lang_path_cz,
    "po": lang_path_po,
    "es_latam": lang_path_es_latam,
}

LANG_NUMBERS = {
    1: "jp",
    2: "jp",
    3: "kr",
    4: "ch",
    5: "fr",
    6: "de",
    7: "sp",
    8: "it",
    9: "en",
    10: "cz",
    11: "jp",
    12: "ch",
    13: "po",
    14: "es_latam",
}


def _load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class Translator:
    def __init__(self, language):
        short_language = LANG_NUMBERS.get(int(language), "en")
        self.filepath = LANG_PATHS.get(short_language, lang_path_en)
        try:
            self.translations = _load_json(self.filepath)
        except FileNotFoundError:
            raise Exception(f"Translation file not found: {self.filepath}")
        except json.JSONDecodeError:
            raise Exception(f"Invalid JSON format in translation file: {self.filepath}")
        self._load_fallback()

    def _load_fallback(self):
        """Read the English strings once, so a missing key never reads a file
        while a card is being reviewed."""
        self._fallback_error = None
        if self.filepath == lang_path_en:
            self._fallback = self.translations
            return
        try:
            self._fallback = _load_json(lang_path_en)
        except Exception as e:
            self._fallback = {}
            self._fallback_error = e

    def translate(self, key, **kwargs):
        # Track which translation file is being used
        source_file = self.filepath
        template = self.translations.get(key, None)

        # Fallback to English if key not found
        if template is None:
            if self._fallback_error is not None:
                raise Exception(f"Fallback translation failed: {self._fallback_error}")
            template = self._fallback.get(key, key)
            source_file = lang_path_en  # Now using fallback file

        try:
            return template.format(**kwargs)
        except KeyError as e:
            missing_key = str(e).strip("'")
            available = list(kwargs.keys())
            raise Exception(
                f"Translation error in key '{key}'\n"
                f"• Missing placeholder: {missing_key}\n"
                f"• Translation file: {source_file}\n"
                f"• Available arguments: {available}"
            )

    def change_language(self, language):
        """Reloads the translation file for a new language.

        Any error — an unparsable ``language`` id or a failed file reload —
        is swallowed (printed, not raised), leaving the previous language
        intact, so a bad setting can never crash the caller.
        """
        try:
            short_language = LANG_NUMBERS.get(int(language), "en")
            filepath = LANG_PATHS.get(short_language, lang_path_en)
            self.translations = _load_json(filepath)
            self.filepath = filepath
            self._load_fallback()
        except Exception as e:
            print(f"Ankimon: Error reloading language {language}: {e}")
