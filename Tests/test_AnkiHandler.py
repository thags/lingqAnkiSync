import pytest
from unittest.mock import patch, MagicMock, ANY, call
from LingqAnkiSync import AnkiHandler
from LingqAnkiSync.Models.AnkiCard import AnkiCard


@pytest.fixture
def sampleAnkiCardObject():
    return AnkiCard(
        primaryKey=12345,
        word="test_word",
        translations=["test_translation1", "test_translation2"],
        interval=5,
        level="recognized",
        tags=["tag1"],
        sentence="This is a test sentence.",
        importance=3,
        popularity=0,
    )


@pytest.fixture
def mockInternalAnkiCard():
    mock_card = MagicMock()
    mock_card.id = 789
    mock_card.interval = 10

    mock_note = MagicMock()
    note_data = {
        "LingqPK": "67890",
        "Front": "another_word",
        "Back": "1. here is a translation 2. here is another translation",
        "LingqLevel": "new",
        "Sentence": "another test sentence",
        "LingqImportance": "2",
    }
    mock_note.__getitem__.side_effect = note_data.get
    mock_note.tags = ["test", "test2"]

    # card.note()
    mock_card.note.return_value = mock_note

    return mock_card


class TestCreateNote:
    @patch("LingqAnkiSync.AnkiHandler.CreateNoteTypeIfNotExist")
    @patch("LingqAnkiSync.AnkiHandler.DoesDuplicateCardExistInDeck")
    def test_create_note_returns_false_when_duplicate_exists(
        self, mock_duplicate_check, mock_create_note_type, sampleAnkiCardObject
    ):
        mock_duplicate_check.return_value = True

        assert not AnkiHandler.CreateNote(sampleAnkiCardObject, "test_deck", "es")

        mock_duplicate_check.assert_called_once_with(sampleAnkiCardObject.primaryKey, "test_deck", "es")
        mock_create_note_type.assert_not_called()

    @patch("LingqAnkiSync.AnkiHandler.CreateNoteTypeIfNotExist")
    @patch("LingqAnkiSync.AnkiHandler.DoesDuplicateCardExistInDeck")
    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_create_note_when_no_duplicate_exists(
        self, mock_mw, mock_duplicate_check, mock_create_note_type, sampleAnkiCardObject
    ):
        mock_duplicate_check.return_value = False

        deck_id = 123
        mock_model = MagicMock()
        mock_mw.col.models.byName.return_value = mock_model
        mock_mw.col.decks.id.return_value = deck_id

        note_id = 456
        mock_note = MagicMock()
        mock_note.id = note_id
        mock_note.card_ids.return_value = [987]

        with patch("LingqAnkiSync.AnkiHandler.Note", return_value=mock_note):
            result = AnkiHandler.CreateNote(sampleAnkiCardObject, "test_deck", "es")

        assert result
        mock_duplicate_check.assert_called_once_with(sampleAnkiCardObject.primaryKey, "test_deck", "es")
        mock_create_note_type.assert_called_once_with("es")
        mock_mw.col.models.byName.assert_called_once_with("lingqAnkiSync_es")
        mock_mw.col.add_note.assert_called_once_with(mock_note, deck_id)
        # The scheduling API takes card IDs, not the note ID.
        mock_mw.col.sched.set_due_date.assert_called_once_with(
            mock_note.card_ids.return_value, str(sampleAnkiCardObject.interval)
        )

        mock_note.__setitem__.assert_any_call("LingqPK", ANY)
        mock_note.__setitem__.assert_any_call("Front", ANY)
        mock_note.__setitem__.assert_any_call("Back", ANY)
        mock_note.__setitem__.assert_any_call("LingqLevel", ANY)
        mock_note.__setitem__.assert_any_call("Sentence", ANY)
        mock_note.__setitem__.assert_any_call("LingqImportance", ANY)
        assert mock_note.tags is not None


class TestCreateAnkiCardObject:
    @patch("LingqAnkiSync.AnkiHandler.GetIntervalFromCard")
    def test_create_anki_card_object_conversion(self, mock_get_interval, mockInternalAnkiCard):
        mock_get_interval.side_effect = lambda card_id: mockInternalAnkiCard.interval

        result = AnkiHandler._CreateAnkiCardObject(mockInternalAnkiCard, mockInternalAnkiCard.id)

        assert result.primaryKey == 67890
        assert result.word == "another_word"
        # TODO eventually we want the AnkiHandler to be smarter about splitting the translations text
        assert result.translations == ["1. here is a translation 2. here is another translation"]
        # assert result.translations == mock_anki_card.note()["Back"]
        assert result.interval == 10
        assert result.level == "new"
        assert result.tags == ["test", "test2"]
        assert result.sentence == "another test sentence"
        assert result.importance == "2"

        mock_get_interval.assert_called_once_with(mockInternalAnkiCard.id)


class TestUpdateCardLevel:
    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_update_card_level(self, mock_mw):
        mock_mw.col.find_cards.return_value = [123]
        mock_card = MagicMock()
        mock_mw.col.get_card.return_value = mock_card
        mock_note = MagicMock()
        mock_card.note.return_value = mock_note

        AnkiHandler.UpdateCardLevel("test_deck", 12345, "known")

        mock_mw.col.get_card.assert_called_once_with(123)
        mock_note.__setitem__.assert_called_once_with("LingqLevel", "known")
        mock_mw.col.update_note.assert_called_once_with(mock_note)


class TestImportBatch:
    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_same_primary_key_in_another_language_is_not_a_duplicate(self, mock_mw):
        mock_mw.col.find_cards.return_value = [10]
        mock_mw.col.get_card.return_value.note.return_value.note_type.return_value = {
            "name": "lingqAnkiSync_de"
        }
        assert not AnkiHandler.DoesDuplicateCardExistInDeck(123, "shared", "es")

    @patch("LingqAnkiSync.AnkiHandler.CreateNote", return_value=True)
    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_checks_deck_once_and_skips_existing_and_repeated_ids(
        self, mock_mw, mock_create, sampleAnkiCardObject
    ):
        mock_mw.col.find_cards.return_value = [10]
        note = MagicMock()
        note.note_type.return_value = {"name": "lingqAnkiSync_es"}
        note.__contains__.side_effect = lambda field: field == "LingqPK"
        note.__getitem__.return_value = str(sampleAnkiCardObject.primaryKey)
        mock_mw.col.get_card.return_value.note.return_value = note
        another = AnkiCard(99, "word", ["meaning"], 0, "new", [], "", 0)
        count = AnkiHandler.CreateNotesFromCards(
            [sampleAnkiCardObject, another, another], "deck", "es"
        )
        assert count == 1
        mock_mw.col.find_cards.assert_called_once_with('deck:"deck"')
        mock_create.assert_called_once_with(another, "deck", "es", checkDuplicate=False)

    @patch("LingqAnkiSync.AnkiHandler.CreateNote", return_value=True)
    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_progress_counts_duplicates_and_finishes(self, mock_mw, mock_create, sampleAnkiCardObject):
        mock_mw.col.find_cards.return_value = []
        another = AnkiCard(99, "other", ["meaning"], 0, "new", [], "", 0)
        progress = MagicMock()
        count = AnkiHandler.CreateNotesFromCards(
            [sampleAnkiCardObject, sampleAnkiCardObject, another], "deck", "es", progress
        )
        assert count == 2
        assert progress.call_args_list == [
            call(0, 3), call(3, 3)
        ]
        assert mock_create.call_count == 2

    @patch("LingqAnkiSync.AnkiHandler.CreateNote", return_value=True)
    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_long_import_reports_intermediate_progress(self, mock_mw, mock_create, sampleAnkiCardObject):
        mock_mw.col.find_cards.return_value = []
        progress = MagicMock()
        AnkiHandler.CreateNotesFromCards(
            [sampleAnkiCardObject] * 26, "deck", "es", progress
        )
        assert progress.call_args_list == [call(0, 26), call(25, 26), call(26, 26)]


class TestGetAllCardsInDeck:
    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_language_filter_skips_other_note_types(self, mock_mw):
        spanish = MagicMock()
        german = MagicMock()
        spanish.note.return_value.note_type.return_value = {"name": "lingqAnkiSync_es"}
        german.note.return_value.note_type.return_value = {"name": "lingqAnkiSync_de"}
        spanish.note.return_value.keys.return_value = [
            "LingqPK", "LingqLevel", "Front", "Back", "Sentence", "LingqImportance"
        ]
        spanish.note.return_value.__getitem__.side_effect = lambda field: {
            "LingqPK": "1", "LingqLevel": "new"
        }.get(field, "")
        mock_mw.col.find_cards.return_value = [1, 2]
        mock_mw.col.get_card.side_effect = [spanish, german]
        with patch("LingqAnkiSync.AnkiHandler._CreateAnkiCardObject", return_value="Spanish card"):
            assert list(AnkiHandler.IterCardsInDeck("mixed", "es")) == [
                (1, "Spanish card"), (2, None)
            ]

    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_skips_non_lingq_and_incomplete_notes(self, mock_mw):
        def make_card(fields):
            card = MagicMock()
            note = MagicMock()
            note.keys.return_value = fields.keys()
            note.__getitem__.side_effect = fields.__getitem__
            note.tags = []
            card.note.return_value = note
            return card

        valid = make_card({
            "LingqPK": "123", "LingqLevel": "new", "Front": "word",
            "Back": "meaning", "Sentence": "", "LingqImportance": "1",
        })
        ordinary = make_card({"Front": "another word"})
        empty_pk = make_card({"LingqPK": "", "LingqLevel": "new"})
        mock_mw.col.find_cards.return_value = [1, 2, 3]
        mock_mw.col.get_card.side_effect = [valid, ordinary, empty_pk]
        mock_mw.col.db.scalar.return_value = 5

        cards = AnkiHandler.GetAllCardsInDeck("mixed")

        assert len(cards) == 1
        assert cards[0].primaryKey == 123

    @patch("LingqAnkiSync.AnkiHandler.mw")
    def test_detail_iterator_distinguishes_other_type_and_missing_fields(self, mock_mw):
        other = MagicMock()
        other.note.return_value.note_type.return_value = {"name": "lingqAnkiSync_de"}
        invalid = MagicMock()
        invalid.note.return_value.note_type.return_value = {"name": "lingqAnkiSync_es"}
        invalid.note.return_value.keys.return_value = ["Front"]
        mock_mw.col.find_cards.return_value = [1, 2]
        mock_mw.col.get_card.side_effect = [other, invalid]
        assert list(AnkiHandler.IterDeckCardDetails("mixed", "es")) == [
            (1, None, "other_note_type"), (2, None, "invalid_details")
        ]
