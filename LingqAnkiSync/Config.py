from .Models.Lingq import Lingq
from typing import Dict
from copy import deepcopy

# fmt: off
lingqLangcodes = [
    'ar','hk','ca','zh','cs','da','nl','fi','el','he','id','it','ja','ko','la','no','fa','pl','pt',
    'ro','ru','sv','tr','uk','af','hy','be','bg','eo','ka','gu','hi','hu','is','km','mk','ms','pa',
    'sk','sl','sw','tl','vi', 'en', 'fr', 'de', 'es'
]
# fmt: on

DEFAULT_INTERVAL_SETTINGS = {
    "import": {
        Lingq.LEVEL_1: {"mode": "range", "min": 0, "max": 0},
        Lingq.LEVEL_2: {"mode": "range", "min": 5, "max": 13},
        Lingq.LEVEL_3: {"mode": "range", "min": 13, "max": 34},
        Lingq.LEVEL_4: {"mode": "range", "min": 34, "max": 85},
        Lingq.LEVEL_KNOWN: {"mode": "range", "min": 85, "max": 170},
    },
    "sync": {
        Lingq.LEVEL_2: 5,
        Lingq.LEVEL_3: 13,
        Lingq.LEVEL_4: 34,
        Lingq.LEVEL_KNOWN: 85,
    },
}

MAX_INTERVAL_DAYS = 36500


def ValidateIntervalSettings(settings):
    """Reject invalid saved settings before they affect card scheduling."""
    if not isinstance(settings, dict) or set(settings) != {"import", "sync"}:
        raise ValueError("Interval settings must contain import and sync rules.")
    rules, thresholds = settings["import"], settings["sync"]
    if not isinstance(rules, dict) or set(rules) != set(Lingq.LEVELS):
        raise ValueError("Set an import interval for every LingQ level.")
    for level in Lingq.LEVELS:
        rule = rules[level]
        if not isinstance(rule, dict) or rule.get("mode") not in ("fixed", "range"):
            raise ValueError(f"Choose fixed days or a range for {level}.")
        keys = {"mode", "days"} if rule["mode"] == "fixed" else {"mode", "min", "max"}
        if set(rule) != keys:
            raise ValueError(f"Complete the import interval for {level}.")
        values = (rule["days"],) if rule["mode"] == "fixed" else (rule["min"], rule["max"])
        if any(type(value) is not int or not 0 <= value <= MAX_INTERVAL_DAYS for value in values):
            raise ValueError(f"Use whole days from 0 to {MAX_INTERVAL_DAYS} for {level}.")
        if rule["mode"] == "range" and rule["min"] > rule["max"]:
            raise ValueError(f"The start of the {level} range must not exceed its end.")
    if not isinstance(thresholds, dict) or set(thresholds) != set(Lingq.LEVELS[1:]):
        raise ValueError("Set sync thresholds for Recognized, Familiar, Learned, and Known.")
    previous = 0
    for level in Lingq.LEVELS[1:]:
        value = thresholds[level]
        if type(value) is not int or not previous < value <= MAX_INTERVAL_DAYS:
            raise ValueError(f"The {level} sync threshold must exceed the previous level's threshold.")
        previous = value


class Config:
    def __init__(self, addonManager):
        self.addonManager = addonManager
        self.config = self.addonManager.getConfig(__name__)

    def _GetConfig(self, fieldName: str) -> str:
        value = self.config.get(fieldName)
        return "" if value is None or value == "" else str(value)

    def _SetConfig(self, fieldName: str, set_to: str):
        self.config[fieldName] = set_to
        self.addonManager.writeConfig(__name__, self.config)

    def GetApiKey(self):
        return self._GetConfig("apiKey")

    def SetApiKey(self, set_to: str):
        self._SetConfig("apiKey", set_to)

    def GetLanguageCode(self):
        return self._GetConfig("languageCode")

    def SetLanguageCode(self, set_to: str):
        self._SetConfig("languageCode", set_to)

    def GetDeckForLanguage(self, languageCode: str) -> str:
        decks = self.config.get("decksByLanguage") or {}
        return decks.get(languageCode, "")

    def SetDeckForLanguage(self, languageCode: str, deckName: str):
        decks = dict(self.config.get("decksByLanguage") or {})
        decks[languageCode] = deckName
        self._SetConfig("decksByLanguage", decks)

    @staticmethod
    def DefaultIntervalSettings():
        return deepcopy(DEFAULT_INTERVAL_SETTINGS)

    def GetIntervalSettingsForLanguage(self, languageCode: str):
        saved = (self.config.get("intervalSettingsByLanguage") or {}).get(languageCode)
        if saved is None:
            return self.DefaultIntervalSettings()
        ValidateIntervalSettings(saved)
        return deepcopy(saved)

    def SetIntervalSettingsForLanguage(self, languageCode: str, settings):
        if languageCode not in lingqLangcodes:
            raise ValueError("Select a supported LingQ language.")
        ValidateIntervalSettings(settings)
        saved = dict(self.config.get("intervalSettingsByLanguage") or {})
        saved[languageCode] = deepcopy(settings)
        self._SetConfig("intervalSettingsByLanguage", saved)

    def HasCustomIntervals(self, languageCode: str) -> bool:
        return self.GetIntervalSettingsForLanguage(languageCode) != self.DefaultIntervalSettings()

    def GetLevelToInterval(self, languageCode: str = None) -> Dict[str, int]:
        # "new" has no incoming threshold. The remaining values control
        # both the next-level increase and optional current-level decrease.
        settings = self.GetIntervalSettingsForLanguage(languageCode or self.GetLanguageCode())
        return {Lingq.LEVEL_1: 0, **settings["sync"]}
