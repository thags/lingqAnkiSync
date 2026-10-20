import pytest
from unittest.mock import Mock, patch
from LingqAnkiSync.UIActionHandler import ActionHandler
from LingqAnkiSync.Models.AnkiCard import AnkiCard
from LingqAnkiSync.Models.Lingq import Lingq
from LingqAnkiSync.LingqApi import LingqApi
from LingqAnkiSync.Converter import LevelToLingqStatus
from requests.exceptions import Timeout, HTTPError
from requests import Response


@pytest.fixture
def mockAddonManager():
    mockManager = Mock()
    mockConfig = {"apiKey": "test_api_key", "languageCode": "es"}
    mockManager.getConfig.return_value = mockConfig
    mockManager.writeConfig.return_value = None
    return mockManager


@pytest.fixture
def sampleLevelToInterval():
    return {"new": 0, "recognized": 5, "familiar": 10, "learned": 25, "known": 50}


@pytest.fixture
def actionHandler(mockAddonManager, sampleLevelToInterval):
    handler = ActionHandler(mockAddonManager)
    with patch.object(handler.config, "GetLevelToInterval", return_value=sampleLevelToInterval):
        yield handler


@pytest.fixture
def sampleAnkiCards():
    return [
        AnkiCard(
            primaryKey=12345,
            word="test_word_1",
            translations=["test_translation_1"],
            interval=10,  # Should trigger status increase
            level="new",
            tags=["tag1"],
            sentence="Test sentence one",
            importance=3,
            popularity=5,
        ),
        AnkiCard(
            primaryKey=67890,
            word="test_word_2",
            translations=["test_translation_2"],
            interval=2,  # Should trigger downgrade
            level="recognized",
            tags=["tag2"],
            sentence="Test sentence two",
            importance=2,
            popularity=3,
        ),
        AnkiCard(
            primaryKey=11111,
            word="test_word_3",
            translations=["test_translation_3"],
            interval=300,  # Very high interval should still only trigger single status increase
            level="familiar",
            tags=["tag3"],
            sentence="Test sentence three",
            importance=4,
            popularity=7,
        ),
        AnkiCard(
            primaryKey=22222,
            word="test_word_4",
            translations=["test_translation_4"],
            interval=10,  # No status increase
            level="recognized",
            tags=["tag4"],
            sentence="Test sentence four",
            importance=3,
            popularity=8,
        ),
    ]


@pytest.fixture
def sampleLingqs():
    return [
        Lingq(
            primaryKey=1,
            word="test_lingq_1",
            translations=["test_translation_1"],
            status=1,
            extendedStatus=0,
            tags=["tag1"],
            fragment="Test fragment one",
            importance=3,
            popularity=5,
        ),
        Lingq(
            primaryKey=2,
            word="test_lingq_2",
            translations=["test_translation_2"],
            status=2,
            extendedStatus=0,
            tags=["tag2"],
            fragment="Test fragment two",
            importance=2,
            popularity=3,
        ),
    ]


class TestUIActionHandler:
    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "GetLingqs")
    @patch("LingqAnkiSync.UIActionHandler.LingqsToAnkiCards")
    def test_import_lingqs_to_anki(
        self, mockConverter, mockGetLingqs, mockAnkiHandler, actionHandler, sampleLingqs
    ):
        mockGetLingqs.return_value = sampleLingqs

        mockCards = [Mock(), Mock()]
        mockConverter.return_value = mockCards

        mockAnkiHandler.CreateNotesFromCards.return_value = 2

        result = actionHandler.ImportLingqsToAnki("TestDeck", importKnowns=True)

        assert result.imported == 2
        assert result.already_present == 0
        mockGetLingqs.assert_called_once_with(True)
        mockConverter.assert_called_once_with(
            sampleLingqs, actionHandler.config.GetLevelToInterval(),
            actionHandler.config.GetIntervalSettingsForLanguage("es")["import"],
        )
        mockAnkiHandler.CreateNotesFromCards.assert_called_once_with(mockCards, "TestDeck", "es")

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "SyncOne", return_value=True)
    def test_sync_lingq_status_with_progress_callback(
        self, mockSyncOne, mockAnkiHandler, actionHandler, sampleAnkiCards
    ):
        mockAnkiHandler.IterDeckCardDetails.return_value = [
            (i, card, None) for i, card in enumerate(sampleAnkiCards, 1)
        ]
        mockAnkiHandler.CountCardsInDeck.return_value = len(sampleAnkiCards)
        progressCallback = Mock()

        actionHandler.SyncLingqStatusToLingq("TestDeck", progressCallback=progressCallback)

        assert mockSyncOne.call_count == 2
        assert progressCallback.call_count == 4
        progressCallback.assert_any_call(4, 4, "test_word_4", None)

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "SyncOne", return_value=True)
    def test_sync_lingq_status_to_lingq(
        self,
        mockSyncOne,
        mockAnkiHandler,
        actionHandler,
        sampleAnkiCards,
    ):
        mockAnkiHandler.IterDeckCardDetails.return_value = [
            (i, card, None) for i, card in enumerate(sampleAnkiCards, 1)
        ]
        mockAnkiHandler.CountCardsInDeck.return_value = len(sampleAnkiCards)

        result = actionHandler.SyncLingqStatusToLingq(
            "TestDeck", downgrade=True
        )

        assert (result.increases, result.decreases, result.skipped, result.updated_on_lingq) == (2, 1, 0, 3)
        assert mockSyncOne.call_count == 3
        assert mockAnkiHandler.UpdateCardLevelById.call_count == 3

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    def test_preview_counts_ineligible_and_invalid_cards(
        self, mockAnkiHandler, actionHandler, sampleAnkiCards
    ):
        sampleAnkiCards[0].level = "invalid"
        mockAnkiHandler.IterDeckCardDetails.return_value = [
            (i, card, None) for i, card in enumerate(sampleAnkiCards, 1)
        ] + [(5, None, "other_note_type"), (6, None, "invalid_details")]

        preview = actionHandler.PreviewSync("TestDeck", downgrade=True)

        assert preview.increases == 1
        assert preview.decreases == 1
        assert preview.skipped == 3
        assert preview.matching == 5
        assert (preview.other_note_type, preview.invalid_details, preview.unchanged) == (1, 2, 1)
        mockAnkiHandler.UpdateCardLevel.assert_not_called()

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "SyncOne", return_value=True)
    def test_sync_uses_one_level_increase_for_long_interval(
        self, mock_sync, mock_anki, actionHandler, sampleAnkiCards
    ):
        card = sampleAnkiCards[2]
        mock_anki.IterDeckCardDetails.return_value = [(77, card, None)]
        mock_anki.CountCardsInDeck.return_value = 1

        result = actionHandler.SyncLingqStatusToLingq("TestDeck")

        lingq = mock_sync.call_args[0][0]
        assert (lingq.status, lingq.extendedStatus) == LevelToLingqStatus("learned")
        assert result.increases == 1
        mock_anki.UpdateCardLevelById.assert_called_once_with(77, "learned")

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "SyncOne")
    def test_failed_card_stays_unmodified_and_next_card_continues(
        self, mock_sync, mock_anki, actionHandler, sampleAnkiCards
    ):
        mock_anki.IterDeckCardDetails.return_value = [(11, sampleAnkiCards[0], None), (22, sampleAnkiCards[2], None)]
        mock_anki.CountCardsInDeck.return_value = 2
        mock_sync.side_effect = [Timeout("timed out"), False]

        result = actionHandler.SyncLingqStatusToLingq("TestDeck")

        assert (result.increases, result.failed, result.updated_on_lingq) == (1, 1, 0)
        assert "timed out" in result.first_error
        mock_anki.UpdateCardLevelById.assert_called_once_with(22, "learned")

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "SyncOne", return_value=None)
    def test_remote_higher_level_keeps_local_level_unchanged(
        self, mock_sync, mock_anki, actionHandler, sampleAnkiCards
    ):
        mock_anki.IterDeckCardDetails.return_value = [(11, sampleAnkiCards[0], None)]
        mock_anki.CountCardsInDeck.return_value = 1
        result = actionHandler.SyncLingqStatusToLingq("TestDeck")
        assert result.conflicts == 1
        mock_anki.UpdateCardLevelById.assert_not_called()
        assert mock_sync.call_args.kwargs["allowDowngrade"] is False

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "SyncOne")
    def test_first_success_is_saved_before_second_request(
        self, mock_sync, mock_anki, actionHandler, sampleAnkiCards
    ):
        mock_anki.IterDeckCardDetails.return_value = [(11, sampleAnkiCards[0], None), (22, sampleAnkiCards[2], None)]
        mock_anki.CountCardsInDeck.return_value = 2

        def sync_one(*args, **kwargs):
            if mock_sync.call_count == 2:
                mock_anki.UpdateCardLevelById.assert_called_once_with(11, "recognized")
                raise Timeout("interrupted")
            return True

        mock_sync.side_effect = sync_one
        result = actionHandler.SyncLingqStatusToLingq("TestDeck")
        assert result.updated_on_lingq == 1
        assert result.failed == 1

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "SyncOne")
    def test_auth_failure_stops_before_other_cards(
        self, mock_sync, mock_anki, actionHandler, sampleAnkiCards
    ):
        mock_anki.IterDeckCardDetails.return_value = [
            (i, card, None) for i, card in enumerate(sampleAnkiCards, 1)
        ]
        mock_anki.CountCardsInDeck.return_value = 4
        response = Response()
        response.status_code = 401
        mock_sync.side_effect = HTTPError("Unauthorized", response=response)

        result = actionHandler.SyncLingqStatusToLingq("TestDeck")

        assert result.failed == 1
        assert result.not_attempted == 3
        mock_sync.assert_called_once()

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "GetLingqs")
    @patch("LingqAnkiSync.UIActionHandler.LingqsToAnkiCards")
    def test_import_counts_duplicates_and_reports_fetch_progress(
        self, mock_convert, mock_fetch, mock_anki, actionHandler, sampleLingqs
    ):
        mock_fetch.return_value = sampleLingqs
        mock_convert.return_value = [Mock(), Mock()]
        mock_anki.CreateNotesFromCards.return_value = 1
        progress = Mock()

        result = actionHandler.ImportLingqsToAnki("TestDeck", False, progress)

        assert result.imported == 1
        assert result.already_present == 1
        assert result.skipped_no_hints == 0
        mock_fetch.assert_called_once()
        mock_fetch.call_args.args[1](2, 3)
        progress.assert_called_once_with("fetch", 2, 3)
        mock_anki.CreateNotesFromCards.call_args.args[3](1, 2)
        progress.assert_called_with("add", 1, 2)

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    def test_preview_separates_mixed_deck_and_unchanged_cards(
        self, mock_anki, actionHandler, sampleAnkiCards
    ):
        mock_anki.IterDeckCardDetails.return_value = [
            (1, None, "other_note_type"), (2, None, "invalid_details"),
            (3, sampleAnkiCards[3], None), (4, sampleAnkiCards[0], None),
        ]
        preview = actionHandler.PreviewSync("mixed", languageCode="es")
        assert (preview.increases, preview.decreases, preview.skipped) == (1, 0, 2)
        assert (preview.other_note_type, preview.invalid_details, preview.unchanged) == (1, 1, 1)
        assert preview.matching == 3

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    def test_preview_uses_thresholds_for_selected_language(
        self, mock_anki, mockAddonManager, sampleAnkiCards
    ):
        handler = ActionHandler(mockAddonManager)
        spanish = handler.config.DefaultIntervalSettings()
        spanish["sync"]["recognized"] = 10
        handler.config.SetIntervalSettingsForLanguage("es", spanish)
        sampleAnkiCards[0].interval = 6
        mock_anki.IterDeckCardDetails.return_value = [(1, sampleAnkiCards[0], None)]
        assert handler.PreviewSync("deck", languageCode="es").unchanged == 1
        assert handler.PreviewSync("deck", languageCode="de").increases == 1

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    @patch.object(LingqApi, "SyncOne", return_value=True)
    def test_sync_uses_saved_thresholds(
        self, mock_sync, mock_anki, mockAddonManager, sampleAnkiCards
    ):
        handler = ActionHandler(mockAddonManager)
        spanish = handler.config.DefaultIntervalSettings()
        spanish["sync"]["recognized"] = 10
        handler.config.SetIntervalSettingsForLanguage("es", spanish)
        sampleAnkiCards[0].interval = 6
        mock_anki.IterDeckCardDetails.return_value = [(1, sampleAnkiCards[0], None)]
        mock_anki.CountCardsInDeck.return_value = 1
        result = handler.SyncLingqStatusToLingq("deck")
        assert result.unchanged == 1
        mock_sync.assert_not_called()

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    def test_empty_and_wrong_language_decks_have_no_matching_cards(self, mock_anki, actionHandler):
        mock_anki.IterDeckCardDetails.return_value = []
        assert actionHandler.PreviewSync("empty").matching == 0
        mock_anki.IterDeckCardDetails.return_value = [(1, None, "other_note_type")]
        preview = actionHandler.PreviewSync("wrong-language")
        assert preview.matching == 0
        assert preview.other_note_type == 1

    @patch("LingqAnkiSync.UIActionHandler.AnkiHandler")
    def test_sync_result_classifies_non_update_cards(self, mock_anki, actionHandler, sampleAnkiCards):
        mock_anki.CountCardsInDeck.return_value = 3
        mock_anki.IterDeckCardDetails.return_value = [
            (1, None, "other_note_type"), (2, None, "invalid_details"),
            (3, sampleAnkiCards[3], None),
        ]
        result = actionHandler.SyncLingqStatusToLingq("mixed")
        assert (result.skipped, result.other_note_type, result.invalid_details, result.unchanged) == (2, 1, 1, 1)

    def test_prep_cards_for_update_only_increase(
        self, actionHandler, sampleAnkiCards, sampleLevelToInterval
    ):
        cardsToIncrease, cardsToDecrease, toIgnore = actionHandler._PrepCardsForUpdate(
            sampleAnkiCards, sampleLevelToInterval, downgrade=False
        )
        assert len(cardsToIncrease) == 2
        assert len(cardsToDecrease) == 0  # No downgrades when downgrade=False

        words = [card.word for card in cardsToIncrease]
        assert "test_word_1" in words
        assert "test_word_4" not in words

        assert "learned" in [card.level for card in cardsToIncrease if card.word == "test_word_3"]

    def test_prep_cards_for_update_increase_and_decrease(
        self, actionHandler, sampleAnkiCards, sampleLevelToInterval
    ):
        cardsToIncrease, cardsToDecrease, toIgnore = actionHandler._PrepCardsForUpdate(
            sampleAnkiCards, sampleLevelToInterval, downgrade=True
        )
        assert len(cardsToIncrease) == 2
        assert len(cardsToDecrease) == 1

        increaseWords = [card.word for card in cardsToIncrease]
        assert "test_word_1" in increaseWords
        assert "test_word_4" not in increaseWords

        decreaseWords = [card.word for card in cardsToDecrease]
        assert "test_word_2" in decreaseWords
        assert "test_word_4" not in decreaseWords

        assert "learned" in [card.level for card in cardsToIncrease if card.word == "test_word_3"]

    def test_check_language_code_valid(self, actionHandler):
        actionHandler._CheckLanguageCode("es")
        actionHandler._CheckLanguageCode("en")
        actionHandler._CheckLanguageCode("de")

    def test_check_language_code_invalid(self, actionHandler):
        with pytest.raises(ValueError) as excinfo:
            actionHandler._CheckLanguageCode("zz")

        assert 'Language code "zz" is not valid' in str(excinfo.value)
