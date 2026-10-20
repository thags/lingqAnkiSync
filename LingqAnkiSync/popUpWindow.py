from html import escape

from aqt.qt import (
    QLineEdit, QComboBox, QPushButton, QAction, QDialogButtonBox, QDialog,
    QVBoxLayout, QLabel, Qt, QCheckBox, QGridLayout, QSpinBox,
)
from aqt import mw
from aqt.operations import QueryOp
from aqt.utils import showInfo, showWarning, askUser

from .Config import lingqLangcodes, ValidateIntervalSettings, MAX_INTERVAL_DAYS
from .Models.Lingq import Lingq
from .UIActionHandler import ActionHandler


LANGUAGE_NAMES = {
    "ar": "Arabic", "de": "German", "en": "English", "es": "Spanish",
    "fr": "French", "it": "Italian", "ja": "Japanese", "ko": "Korean",
    "nl": "Dutch", "pl": "Polish", "pt": "Portuguese", "ru": "Russian",
    "sv": "Swedish", "tr": "Turkish", "uk": "Ukrainian", "zh": "Chinese",
}

LEVEL_NAMES = {
    "new": "New", "recognized": "Recognized", "familiar": "Familiar",
    "learned": "Learned", "known": "Known",
}


class IntervalSettingsDialog(QDialog):
    def __init__(self, parent, language, config):
        super().__init__(parent)
        self.language = language
        self.config = config
        self.setWindowTitle(f"Interval settings for {LANGUAGE_NAMES.get(language, language.upper())}")
        self.setMinimumWidth(660)
        self.importRows = {}
        self.syncFields = {}
        layout = QVBoxLayout(self)
        importHelp = QLabel(
            "Import: choose a fixed Anki interval or a random day within an inclusive range "
            "for each LingQ level. These settings affect new cards only."
        )
        importHelp.setWordWrap(True)
        layout.addWidget(importHelp)
        importGrid = QGridLayout()
        for column, title in enumerate(("LingQ level", "Import as", "Fixed days", "From", "To", "Result")):
            importGrid.addWidget(QLabel(title), 0, column)
        for row, level in enumerate(Lingq.LEVELS, 1):
            mode = QComboBox()
            mode.setAccessibleName(f"{LEVEL_NAMES[level]} import mode")
            mode.addItem("Fixed", "fixed")
            mode.addItem("Range", "range")
            fixed = self._days_field(f"{LEVEL_NAMES[level]} fixed import days")
            minimum = self._days_field(f"{LEVEL_NAMES[level]} minimum import days")
            maximum = self._days_field(f"{LEVEL_NAMES[level]} maximum import days")
            result = QLabel()
            self.importRows[level] = (mode, fixed, minimum, maximum, result)
            for column, widget in enumerate((QLabel(LEVEL_NAMES[level]), mode, fixed, minimum, maximum, result)):
                importGrid.addWidget(widget, row, column)
            mode.currentIndexChanged.connect(lambda _index, level=level: self._update_row(level))
            for field in (fixed, minimum, maximum):
                field.valueChanged.connect(lambda _value, level=level: self._update_row(level))
        layout.addLayout(importGrid)

        syncHelp = QLabel(
            "Sync: move to the named LingQ level when Anki's review interval is "
            "more than the number of days shown. Decreases use the same boundaries "
            "only when 'Allow LingQ levels to decrease' is checked."
        )
        syncHelp.setWordWrap(True)
        layout.addWidget(syncHelp)
        syncGrid = QGridLayout()
        for row, level in enumerate(Lingq.LEVELS[1:]):
            label = QLabel(f"Move to {LEVEL_NAMES[level]} above")
            field = self._days_field(f"Threshold for {LEVEL_NAMES[level]}")
            example = QLabel()
            self.syncFields[level] = (field, example)
            syncGrid.addWidget(label, row, 0)
            syncGrid.addWidget(field, row, 1)
            syncGrid.addWidget(example, row, 2)
            field.valueChanged.connect(
                lambda value, example=example: example.setText(f"({value + 1}+ days)")
            )
        layout.addLayout(syncGrid)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        restore = buttons.addButton("Restore defaults", QDialogButtonBox.ButtonRole.ResetRole)
        restore.clicked.connect(lambda: self._load(config.DefaultIntervalSettings()))
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._load(config.GetIntervalSettingsForLanguage(language))

    @staticmethod
    def _days_field(name):
        field = QSpinBox()
        field.setRange(0, MAX_INTERVAL_DAYS)
        field.setSuffix(" days")
        field.setAccessibleName(name)
        return field

    def _load(self, settings):
        for level, rule in settings["import"].items():
            mode, fixed, minimum, maximum, _ = self.importRows[level]
            mode.setCurrentIndex(mode.findData(rule["mode"]))
            if rule["mode"] == "fixed":
                fixed.setValue(rule["days"])
                minimum.setValue(rule["days"])
                maximum.setValue(rule["days"])
            else:
                fixed.setValue(rule["min"])
                minimum.setValue(rule["min"])
                maximum.setValue(rule["max"])
            self._update_row(level)
        for level, days in settings["sync"].items():
            self.syncFields[level][0].setValue(days)
            self.syncFields[level][1].setText(f"({days + 1}+ days)")

    def _update_row(self, level):
        mode, fixed, minimum, maximum, result = self.importRows[level]
        is_fixed = mode.currentData() == "fixed"
        fixed.setEnabled(is_fixed)
        minimum.setEnabled(not is_fixed)
        maximum.setEnabled(not is_fixed)
        result.setText(
            f"{fixed.value()} days" if is_fixed else
            f"{minimum.value()}–{maximum.value()} days, random"
        )

    def _save(self):
        settings = {"import": {}, "sync": {}}
        for level, (mode, fixed, minimum, maximum, _) in self.importRows.items():
            settings["import"][level] = (
                {"mode": "fixed", "days": fixed.value()} if mode.currentData() == "fixed"
                else {"mode": "range", "min": minimum.value(), "max": maximum.value()}
            )
        for level, (field, _) in self.syncFields.items():
            settings["sync"][level] = field.value()
        try:
            ValidateIntervalSettings(settings)
        except ValueError as error:
            showWarning(str(error))
            return
        for index, level in enumerate(Lingq.LEVELS):
            rule = settings["import"][level]
            if rule["mode"] == "fixed":
                low = high = rule["days"]
            else:
                low, high = rule["min"], rule["max"]
            if (index > 0 and low < settings["sync"][level]) or (
                index < len(Lingq.LEVELS) - 1
                and high > settings["sync"][Lingq.LEVELS[index + 1]]
            ):
                if not askUser(
                    "These import intervals may make a new card eligible to change "
                    "LingQ level on its next sync. Save these settings anyway?"
                ):
                    return
                break
        self.config.SetIntervalSettingsForLanguage(self.language, settings)
        self.accept()


class UI:
    def __init__(self):
        self.actionHandler = ActionHandler(mw.addonManager)
        self.apiKeyField = QLineEdit()
        self.apiKeyField.setEchoMode(QLineEdit.EchoMode.Password)
        self.languageSelector = QComboBox()
        for code in sorted(lingqLangcodes):
            self.languageSelector.addItem(f"{LANGUAGE_NAMES.get(code, code.upper())} ({code})", code)
        self.importKnownsBox = QCheckBox("Also import known LingQs")
        self.deckSelector = QComboBox()
        self.intervalButton = QPushButton("Interval settings...")
        self.intervalSummary = QLabel()
        self.downgradeLingqsBox = QCheckBox("Allow LingQ levels to decrease")

        self.importButtonBox = QDialogButtonBox()
        self.importButtonBox.addButton(
            QPushButton("Import"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.importButtonBox.addButton(
            QPushButton("Close"), QDialogButtonBox.ButtonRole.RejectRole
        )
        self.syncButtonBox = QDialogButtonBox()
        self.syncButtonBox.addButton(
            QPushButton("Preview and sync"), QDialogButtonBox.ButtonRole.AcceptRole
        )

    def Run(self):
        self.dialog = QDialog(mw)
        self.dialog.setWindowTitle("LingQ and Anki")
        self.dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self.apiKeyField.setText(self.actionHandler.GetApiKey())
        index = self.languageSelector.findData(self.actionHandler.GetLanguageCode())
        self.languageSelector.setCurrentIndex(index if index >= 0 else -1)
        self.deckSelector.addItems(self.actionHandler.GetDeckNames())
        self.languageSelector.currentIndexChanged.connect(self._select_saved_deck)
        self.languageSelector.currentIndexChanged.connect(self._refresh_interval_summary)
        self._select_saved_deck()
        self._refresh_interval_summary()

        layout = QVBoxLayout()
        keyLabel = QLabel('LingQ API key (<a href="https://www.lingq.com/en/accounts/apikey/">get your key</a>):')
        keyLabel.setOpenExternalLinks(True)
        layout.addWidget(keyLabel)
        layout.addWidget(self.apiKeyField)
        reveal = QCheckBox("Show API key")
        reveal.toggled.connect(
            lambda checked: self.apiKeyField.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        layout.addWidget(reveal)
        layout.addWidget(QLabel("LingQ language:"))
        layout.addWidget(self.languageSelector)
        layout.addWidget(QLabel("Anki deck for import and sync (use a dedicated deck):"))
        layout.addWidget(self.deckSelector)
        layout.addWidget(self.intervalButton)
        layout.addWidget(self.intervalSummary)
        layout.addWidget(self.importKnownsBox)
        layout.addWidget(QLabel("Known LingQs receive review intervals when imported; import does not change existing Anki cards."))
        layout.addWidget(self.importButtonBox)
        layout.addWidget(self.downgradeLingqsBox)
        layout.addWidget(self.syncButtonBox)
        self.dialog.setLayout(layout)

        self.importButtonBox.accepted.connect(self.ImportLingqs)
        self.intervalButton.clicked.connect(self.EditIntervals)
        self.importButtonBox.rejected.connect(self.dialog.reject)
        self.syncButtonBox.accepted.connect(self.SyncLingqsBackground)
        self.dialog.exec()

    def _select_saved_deck(self, *_):
        deck = self.actionHandler.GetDeckForLanguage(self.languageSelector.currentData())
        self.deckSelector.setCurrentIndex(self.deckSelector.findText(deck) if deck else -1)

    def _refresh_interval_summary(self, *_):
        language = self.languageSelector.currentData()
        self.intervalButton.setEnabled(language in lingqLangcodes)
        if language in lingqLangcodes:
            source = "Custom" if self.actionHandler.config.HasCustomIntervals(language) else "Default"
            self.intervalSummary.setText(f"{source} import intervals and sync thresholds for this language.")
        else:
            self.intervalSummary.setText("Choose a language to set import intervals and sync thresholds.")

    def EditIntervals(self):
        language = self.languageSelector.currentData()
        if language in lingqLangcodes:
            editor = IntervalSettingsDialog(self.dialog, language, self.actionHandler.config)
            if editor.exec() == QDialog.DialogCode.Accepted:
                self._refresh_interval_summary()

    def _validate(self):
        key = self.apiKeyField.text().strip()
        language = self.languageSelector.currentData()
        deck = self.deckSelector.currentText()
        if not key:
            showWarning("Enter your LingQ API key. The link above opens your key page.")
        elif language not in lingqLangcodes:
            showWarning("Select a LingQ language.")
        elif not deck:
            showWarning("Select an Anki deck before continuing.")
        else:
            return key, language, deck
        return None

    def _run_operation(self, work, success, label):
        self.dialog.setEnabled(False)
        QueryOp(
            parent=mw,
            op=lambda col: work(),
            success=success,
        ).failure(self._failed).with_progress(label).run_in_background()

    def _failed(self, error):
        self.dialog.setEnabled(True)
        showWarning(f"LingQ operation failed: {error}")

    def ImportLingqs(self):
        values = self._validate()
        if values is None:
            return
        key, language, deck = values
        self.actionHandler.SetConfigs(key, language)
        self.actionHandler.SetDeckForLanguage(language, deck)
        self._run_operation(
            lambda: self.actionHandler.ImportLingqsToAnki(
                deck, self.importKnownsBox.isChecked(), self._import_progress
            ),
            self.SuccesfulImport,
            "Fetching LingQs from LingQ...",
        )

    def _import_progress(self, phase, current, total):
        label = (
            f"Fetched {current} of {total} LingQs"
            if phase == "fetch" else f"Adding cards: processed {current} of {total} LingQs"
        )
        mw.taskman.run_on_main(
            lambda: mw.progress.update(
                label=label, value=current, max=total
            )
        )

    def SuccesfulImport(self, result):
        self.dialog.setEnabled(True)
        mw.reset()
        showInfo(
            f"Import complete. Added {result.imported} cards; "
            f"{result.already_present} already in this deck; "
            f"{result.skipped_no_hints} LingQs omitted because they have no translation hints."
        )

    def SyncLingqsBackground(self):
        values = self._validate()
        if values is None:
            return
        key, language, deck = values
        downgrade = self.downgradeLingqsBox.isChecked()
        self._run_operation(
            lambda: self.actionHandler.PreviewSync(deck, downgrade, language),
            lambda preview: self._confirm_sync(preview, key, language, deck, downgrade),
            "Checking cards in the deck...",
        )

    def _confirm_sync(self, preview, key, language, deck, downgrade):
        self.dialog.setEnabled(True)
        if not preview.matching:
            showWarning(
                f"No LingQ cards for {language} were found in '{deck}'. "
                "Select the deck used to import this language before syncing."
            )
            return
        if not preview.increases and not preview.decreases:
            showInfo(
                f"No level changes needed in '{deck}' for {language}. "
                f"{preview.unchanged} cards need no change; "
                f"{preview.invalid_details} have invalid LingQ details; "
                f"{preview.other_note_type} belong to other note types or languages."
            )
            return
        message = (
            f"Sync {deck} with LingQ ({language})?\n\n"
            f"Eligible for increase: {preview.increases}\n"
            f"Eligible for decrease: {preview.decreases}\n"
            f"No change needed: {preview.unchanged}\n"
            f"Invalid LingQ details: {preview.invalid_details}\n"
            f"Other note types or languages: {preview.other_note_type}\n\n"
            "LingQ may already have some of these levels. Sync checks each one before updating."
        )
        if not askUser(message):
            return
        self.actionHandler.SetConfigs(key, language)
        self.actionHandler.SetDeckForLanguage(language, deck)
        self._run_operation(
            lambda: self.actionHandler.SyncLingqStatusToLingq(
                deck, downgrade, progressCallback=self._sync_progress
            ),
            self.SuccesfulSync,
            "Syncing levels to LingQ...",
        )

    def _sync_progress(self, current, total, word, rateLimitSeconds=None):
        label = f'Syncing {current}/{total}: {escape(word)}'
        if rateLimitSeconds:
            label += f"<br>LingQ rate limit: retrying in {rateLimitSeconds} seconds"
        mw.taskman.run_on_main(
            lambda: mw.progress.update(label=label, value=current, max=total)
        )

    def SuccesfulSync(self, result):
        self.dialog.setEnabled(True)
        mw.reset()
        message = (
            f"Sync complete. {result.updated_on_lingq} LingQ levels updated. "
            f"{result.increases} cards confirmed increased, "
            f"{result.decreases} confirmed decreased. "
            f"{result.unchanged} needed no change; "
            f"{result.invalid_details} had invalid LingQ details; "
            f"{result.other_note_type} belonged to other note types or languages."
        )
        if result.failed:
            message += f" {result.failed} cards failed; rerun sync to retry them. First error: {result.first_error}"
        if result.conflicts:
            message += f" {result.conflicts} cards kept their higher LingQ levels."
        if result.not_attempted:
            message += f" Stopped early; {result.not_attempted} cards were not attempted."
        showInfo(message)


def InitializeAnkiMenu():
    action = QAction("Import LingQs from LingQ.com", mw)
    action.triggered.connect(lambda: UI().Run())
    mw.form.menuTools.addAction(action)
