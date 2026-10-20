from LingqAnkiSync.Config import Config, ValidateIntervalSettings
import pytest


class ConfigRepo:
    def __init__(self, apiKey, languageCode):
        self.apikey = apiKey
        self.languageCode = languageCode
        self.itemSet = None

    def getConfig(self, name):
        return {"apiKey": self.apikey, "languageCode": self.languageCode}

    def writeConfig(self, name, setTo):
        self.itemSet = setTo


@pytest.fixture
def addonManager():
    return ConfigRepo("testApiKey", "testLanguageCode")


class TestGets:
    def test_should_get_api_key(self, addonManager):
        result = Config(addonManager).GetApiKey()
        assert result == "testApiKey"

    def test_should_get_language_code(self, addonManager):
        result = Config(addonManager).GetLanguageCode()
        assert result == "testLanguageCode"

    def test_should_get_default_level_to_interval(self, addonManager):
        result = Config(addonManager).GetLevelToInterval()
        assert result == {"new": 0, "recognized": 5, "familiar": 13, "learned": 34, "known": 85}


class TestSets:
    def test_should_set_api_key(self, addonManager):
        Config(addonManager).SetApiKey("testSetApiKey")
        assert addonManager.itemSet["apiKey"] == "testSetApiKey"

    def test_should_set_language_code(self, addonManager):
        Config(addonManager).SetLanguageCode("testSetLanguageCode")
        assert addonManager.itemSet["languageCode"] == "testSetLanguageCode"

    def test_decks_are_saved_separately_by_language(self, addonManager):
        config = Config(addonManager)
        assert config.GetDeckForLanguage("es") == ""
        config.SetDeckForLanguage("es", "Spanish")
        config.SetDeckForLanguage("de", "German")
        assert config.GetDeckForLanguage("es") == "Spanish"
        assert config.GetDeckForLanguage("de") == "German"
        assert addonManager.itemSet["decksByLanguage"] == {"es": "Spanish", "de": "German"}

    def test_intervals_are_isolated_by_language_and_defensive_copies(self, addonManager):
        config = Config(addonManager)
        spanish = config.GetIntervalSettingsForLanguage("es")
        spanish["import"]["recognized"] = {"mode": "fixed", "days": 7}
        spanish["sync"]["recognized"] = 8
        config.SetIntervalSettingsForLanguage("es", spanish)

        assert config.GetLevelToInterval("es")["recognized"] == 8
        assert config.GetLevelToInterval("de")["recognized"] == 5
        assert config.GetIntervalSettingsForLanguage("es")["import"]["recognized"] == {
            "mode": "fixed", "days": 7
        }
        assert config.HasCustomIntervals("es")
        assert not config.HasCustomIntervals("de")
        spanish["sync"]["recognized"] = 999
        assert config.GetLevelToInterval("es")["recognized"] == 8
        config.SetIntervalSettingsForLanguage("de", config.DefaultIntervalSettings())
        assert not config.HasCustomIntervals("de")

    @pytest.mark.parametrize("change", [
        lambda s: s["import"]["new"].update({"min": 2, "max": 1}),
        lambda s: s["import"]["new"].update({"min": -1}),
        lambda s: s["import"]["new"].update({"min": True}),
        lambda s: s["import"]["known"].update({"max": 36501}),
        lambda s: s["sync"].update({"familiar": 5}),
        lambda s: s["sync"].update({"known": "85"}),
        lambda s: s["import"].pop("learned"),
    ])
    def test_invalid_intervals_are_rejected_without_writing(self, addonManager, change):
        config = Config(addonManager)
        settings = config.DefaultIntervalSettings()
        change(settings)
        with pytest.raises(ValueError):
            config.SetIntervalSettingsForLanguage("es", settings)
        assert addonManager.itemSet is None

    def test_old_config_uses_existing_import_ranges_and_sync_thresholds(self, addonManager):
        config = Config(addonManager)
        assert config.GetIntervalSettingsForLanguage("es")["import"] == {
            "new": {"mode": "range", "min": 0, "max": 0},
            "recognized": {"mode": "range", "min": 5, "max": 13},
            "familiar": {"mode": "range", "min": 13, "max": 34},
            "learned": {"mode": "range", "min": 34, "max": 85},
            "known": {"mode": "range", "min": 85, "max": 170},
        }
        assert config.GetLevelToInterval("es") == {
            "new": 0, "recognized": 5, "familiar": 13, "learned": 34, "known": 85,
        }
