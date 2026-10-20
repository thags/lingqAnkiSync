from .Converter import AnkiCardsToLingqs, LingqsToAnkiCards, LevelToLingqStatus
from .LingqApi import LingqApi
from .Config import Config, lingqLangcodes
from .Models.Lingq import Lingq
from .Models.AnkiCard import AnkiCard
from typing import List, Dict, Tuple, NamedTuple
from requests.exceptions import RequestException, HTTPError
from . import AnkiHandler


class ImportResult(NamedTuple):
    imported: int
    already_present: int
    skipped_no_hints: int = 0


class SyncPreview(NamedTuple):
    increases: int
    decreases: int
    skipped: int
    other_note_type: int = 0
    invalid_details: int = 0
    unchanged: int = 0

    @property
    def matching(self) -> int:
        return self.increases + self.decreases + self.invalid_details + self.unchanged


class SyncResult(NamedTuple):
    increases: int
    decreases: int
    skipped: int
    updated_on_lingq: int
    failed: int = 0
    first_error: str = ""
    conflicts: int = 0
    not_attempted: int = 0
    other_note_type: int = 0
    invalid_details: int = 0
    unchanged: int = 0


class ActionHandler:
    def __init__(self, addonManager):
        self.config = Config(addonManager)

    def ImportLingqsToAnki(
        self, deckName: str, importKnowns: bool, progressCallback=None
    ) -> ImportResult:
        apiKey = self.config.GetApiKey()
        languageCode = self.config.GetLanguageCode()
        levelToInterval = self.config.GetLevelToInterval(languageCode)
        importIntervals = self.config.GetIntervalSettingsForLanguage(languageCode)["import"]

        self._CheckLanguageCode(languageCode)

        api = LingqApi(apiKey, languageCode)
        if progressCallback:
            lingqs = api.GetLingqs(
                importKnowns, lambda current, total: progressCallback("fetch", current, total)
            )
        else:
            lingqs = api.GetLingqs(importKnowns)
        cards = LingqsToAnkiCards(lingqs, levelToInterval, importIntervals)
        if progressCallback:
            imported = AnkiHandler.CreateNotesFromCards(
                cards, deckName, languageCode,
                lambda current, total: progressCallback("add", current, total),
            )
        else:
            imported = AnkiHandler.CreateNotesFromCards(cards, deckName, languageCode)
        return ImportResult(imported, len(cards) - imported, api.skipped_no_hints)

    def PreviewSync(
        self, deckName: str, downgrade: bool = False, languageCode: str = None
    ) -> SyncPreview:
        increases = decreases = other_note_type = invalid_details = unchanged = 0
        thresholds = self.config.GetLevelToInterval(languageCode or self.config.GetLanguageCode())
        for _, card, reason in AnkiHandler.IterDeckCardDetails(
            deckName, languageCode or self.config.GetLanguageCode()
        ):
            if reason == "other_note_type":
                other_note_type += 1
                continue
            if reason == "invalid_details" or card.level not in Lingq.LEVELS:
                invalid_details += 1
                continue
            change = self._target_change(card, thresholds, downgrade)
            if change is None:
                unchanged += 1
            elif change[0] == "increase":
                increases += 1
            else:
                decreases += 1
        return SyncPreview(
            increases, decreases, other_note_type + invalid_details,
            other_note_type, invalid_details, unchanged,
        )

    def SyncLingqStatusToLingq(
        self, deckName: str, downgrade: bool = False, progressCallback=None
    ) -> SyncResult:
        apiKey = self.config.GetApiKey()
        languageCode = self.config.GetLanguageCode()
        levelToInterval = self.config.GetLevelToInterval(languageCode)

        self._CheckLanguageCode(languageCode)

        total = AnkiHandler.CountCardsInDeck(deckName)
        increases = decreases = skipped = updated = failed = conflicts = 0
        other_note_type = invalid_details = unchanged = 0
        first_error = ""
        not_attempted = 0
        api = LingqApi(apiKey, languageCode)
        for current, (card_id, card, reason) in enumerate(
            AnkiHandler.IterDeckCardDetails(deckName, languageCode), 1
        ):
            halt = False
            if reason == "other_note_type":
                skipped += 1
                other_note_type += 1
            elif reason == "invalid_details" or card.level not in Lingq.LEVELS:
                skipped += 1
                invalid_details += 1
            else:
                change = self._target_change(card, levelToInterval, downgrade)
                if change is None:
                    unchanged += 1
                    if progressCallback:
                        progressCallback(current, total, card.word, None)
                    continue
                direction, level = change
                lingq = AnkiCardsToLingqs([card], levelToInterval)[0]
                lingq.status, lingq.extendedStatus = LevelToLingqStatus(level)
                try:
                    changed = api.SyncOne(
                        lingq,
                        lambda seconds: progressCallback(
                            current - 1, total, card.word, seconds
                        ) if progressCallback else None,
                        allowDowngrade=downgrade,
                    )
                except (RequestException, ValueError) as error:
                    failed += 1
                    if not first_error:
                        first_error = f"{card.word}: {error}"
                    if isinstance(error, HTTPError) and error.response is not None:
                        if error.response.status_code in (401, 403, 429):
                            not_attempted = total - current
                            halt = True
                else:
                    if changed is None:
                        conflicts += 1
                    else:
                        # Write each confirmed result before the next network request.
                        AnkiHandler.UpdateCardLevelById(card_id, level)
                        updated += changed
                        if direction == "increase":
                            increases += 1
                        else:
                            decreases += 1
            if progressCallback:
                progressCallback(current, total, card.word if card else "", None)
            if halt:
                break

        return SyncResult(
            increases, decreases, skipped, updated, failed, first_error, conflicts,
            not_attempted, other_note_type, invalid_details, unchanged,
        )

    def _target_change(self, card, thresholds, downgrade):
        if card is None or card.level not in Lingq.LEVELS:
            return None
        next_level = Lingq.GetNextLevel(card.level)
        if next_level is not None and card.interval > thresholds[next_level]:
            return "increase", next_level
        previous_level = Lingq.GetPrevLevel(card.level)
        if downgrade and previous_level is not None and card.interval < thresholds[card.level]:
            return "decrease", previous_level
        return None

    def _CheckLanguageCode(self, languageCode: str):
        if languageCode not in lingqLangcodes:
            raise ValueError(
                f'Language code "{languageCode}" is not valid. Examples include "es", "de", "ja", etc.'
            )

    def _PrepCardsForUpdate(
        self, ankiCards: List[AnkiCard], levelToInterval: Dict[str, int], downgrade: bool
    ) -> Tuple[List[AnkiCard], List[AnkiCard], List[AnkiCard]]:
        """pre-checking if cards should update, to limit API calls later on
        and prepping card for update in anki db

        :returns three lists of cards that need to be updated in LingQ or ignored due to not being the right noteType
        """
        cardsToIncrease = []
        cardsToDecrease = []
        cardsToIgnore = []

        for card in ankiCards:
            change = self._target_change(card, levelToInterval, downgrade)
            if card.level not in Lingq.LEVELS:
                cardsToIgnore.append(card)
            elif change is not None:
                direction, card.level = change
                if direction == "increase":
                    cardsToIncrease.append(card)
                else:
                    cardsToDecrease.append(card)

        return cardsToIncrease, cardsToDecrease, cardsToIgnore

    def SetConfigs(self, apiKey, languageCode):
        self.config.SetApiKey(apiKey)
        self.config.SetLanguageCode(languageCode)

    def GetDeckNames(self) -> List:
        return AnkiHandler.GetAllDeckNames()

    def GetApiKey(self) -> str:
        return self.config.GetApiKey()

    def GetLanguageCode(self) -> str:
        return self.config.GetLanguageCode()

    def GetDeckForLanguage(self, languageCode: str) -> str:
        return self.config.GetDeckForLanguage(languageCode)

    def SetDeckForLanguage(self, languageCode: str, deckName: str):
        self.config.SetDeckForLanguage(languageCode, deckName)
