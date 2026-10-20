# LingQSync

[![Codacy Badge](https://api.codacy.com/project/badge/Grade/612055df0d874e09ac67d7d3d49ec944)](https://app.codacy.com/gh/thags/lingqAnkiSync?utm_source=github.com&utm_medium=referral&utm_content=thags/lingqAnkiSync&utm_campaign=Badge_Grade)

See it on [AnkiWeb](https://ankiweb.net/shared/info/594879777)

## Builds and releases

Run `make build` from the repository root to create `LingqAnkiSync.ankiaddon`. Each push to `main`, including a merged pull request, builds the add-on and publishes it as a GitHub release with that archive attached. The first release is `v0.1.0`; later releases increase the patch number (for example, `v0.1.1`). Re-running the workflow for a commit that already has a version tag does not create another release. The version lives in the Git tag, not in `manifest.json`.

## Requirements

You will need your [LingQ API key](https://www.lingq.com/en/accounts/apikey/) and an Anki deck dedicated to this language's LingQs.

## Usage

A menu item to open the dialog can be found under Tools > Import LingQs from LingQ.com.

Enter your LingQ API key, choose a language, and select the same dedicated Anki deck for both import and sync. The key is hidden in the dialog unless you select "Show API key". The add-on remembers the last deck selected for each language, along with your key and language.

### Interval settings

Click "Interval settings..." to set the import schedule and sync thresholds for the selected language. For each LingQ level, choose a fixed number of days or an inclusive range. A range picks a random number of days when a card is imported. The defaults match the add-on's previous import behavior. Changing import settings affects only newly imported cards; it does not reschedule existing Anki cards.

The separate sync thresholds control when Anki review intervals change LingQ levels. For example, "Move to Familiar above 13 days" means an Anki interval of 14 days or more is eligible for that change. When decreases are allowed, an interval below the threshold for a card's current level makes it eligible to move down. Sync thresholds affect existing cards on the next sync. The settings dialog warns if newly imported cards could immediately qualify for a level change. Use "Restore defaults" and then "Save" to return to the original settings for that language.

### Import

Click "Import" to fetch LingQs for that language and add new cards to the selected deck. "Also import known LingQs" includes words you have already marked as known in LingQ. These cards receive a longer initial review interval; importing again does not change existing Anki cards or their review history.

The progress window first shows how many LingQs have been fetched, then how many cards have been processed in Anki. The completion message reports cards added, cards already in the deck, and LingQs omitted because they have no translation hints.

As you continue to use lingq.com and create new lingqs in your account, rerun the import in this addon to fetch the new lingqs into anki. This will not interfere with the level of your already-fetched anki cards.

If you want to re-import a word from LingQ into Anki, simply delete the card/note from your anki deck and run the import again.

## Sync

Click "Preview and sync" to check the selected deck before updating LingQ. If the deck has no cards for the selected language, the add-on warns you before syncing. The preview shows cards eligible for an increase or decrease, cards that need no change, cards with invalid LingQ details, and cards from other note types or languages. Confirm it to start sync. By default the add-on does not lower a LingQ level, even if you raised it directly on LingQ; these conflicts are reported. Check "Allow LingQ levels to decrease" to permit decreases. The final message reports what changed, what needed no change, and any failures, conflicts, or invalid cards. Successful cards save their new level in Anki as the sync runs, so rerunning after a network error retries the remaining cards.

Note that you cannot manually set the due date on a card in anki and expect it to update the level in lingq. This is due to the way anki implements their "interval" value. The only way is to review the card.

## What does it currently do?

As the name implies the goal is to sync between lingq and anki. This addon has the following features:

- Import lingq's from a specified language to anki cards
  - This will also set the due date of the anki card based on the "level" in Lingq.
    - The current level to interval definition is in [Config.py](LingqAnkiSync/Config.py)
      - Lingq level : Interval (due date will be current day + interval)
      - 1 : 0
      - 2 : 5
      - 3 : 13
      - 4 : 34
      - 'known' : 85
    - These numbers were chosen so that, with a default ease factor of 2.5, hitting "easy" during your anki review will guarantee that the card will increase in level when synced
    - Use "Interval settings..." to change import intervals and sync thresholds for each language.
- Cards come with some nice default styling and a link to ContextoReverso
  - The default is spanish, you'll need to change the link in the back styling in your deck in Anki for other languages
- You can modify the look of the card, but the fields that are generated are required and can not be altered at this time.
  - A FrontAudio and SentenceAudio field is included in the template so you can populate with AwesomeTTS/HyperTTS on your own
- Sync lingq level based on the interval of the anki card.
  - This will update your level on LingQ.
  - Sync increases or decreases at most one level per card on each run.
  - By default sync will not lower a level already set on LingQ. You can allow decreases in the dialog.
  - Rate limits can make large syncs slow. The progress window shows retry waits.

## Why does it exist?

Lingq is a great tool for reading in your target language, but I prefer to use anki as my SRS. Lingq has an option to export lingqs to anki, however it has some flaws which this addon attempts to address:

1. The cards it sends you have no history, they all start as a "new" level in anki even if your lingq level for the card was "known".
2. There is no syncing between anki and lingq. If I import a card from lingq that has a level of "1", then review it in anki until I know the word, lingq will not update. This means I wouldn't get an accurate % words known when looking at lingq lessons and it breaks the flow to mark an already known word as known in lingq manually. The reverse is also true, if I start reading on lingq and mark a word as known, that word could still be shown as new in anki.
3. If you add a new lingq you have to create a full new anki export via the lingq website. Sometimes anki decks don't merge well, so you could lose progress in anki just to import a new word from lingq.
4. The [lingq API documentation](https://www.lingq.com/apidocs/) is not very good. I want to document some of the undocumented API calls available.

## Future Goals

- Import to custom note type.
- Logging
- Save settings for each language synced with lingq (what deck, note type, etc)
- Allow to "sign in" with username and password instead of needing to copy / paste API key
- Seemless integration with TTS

## Lingq API Documentation

### This is a temporary measure, hopefully lingq updates their own API docs, or I may make a better one than this

### Authentication

There is an API endpoint to retrieve your API key for lingq in their documentation. It's easiest to use this in dev at least.

#### Api auth key is set up in postman as

```json
Type: API Key
Key: Authorization
value: Token {apiKey}
add to: Header
```

### Objects

#### Lingq object

Lingq object is refering to a single lingq (word).

```json
{
    "pk": primaryKey,
    "url": url to get single card info,
    "term": string,
    "fragment": string,
    "importance": int,
    "status": int,
    "extended_status": null,
    "last_reviewed_correct": null,
    "srs_due_date": date,
    "notes": string,
    "audio": null,
    "words": string[],
    "tags": string[],
    "hints": hintObject[],
    "transliteration": {},
    "gTags": [],
    "wordTags": [],
    "readings": {}
}
```

#### Hint object

```json
{
    "id": int,
    "locale": string,
    "text": string,
    "term": string,
    "popularity": int,
    "is_google_translate": bool,
    "flagged": bool
}
```

### GET

#### 1. Get lingqs from a language

`https://www.lingq.com/api/v3/{languageCode}/cards`

Will return this json with the first 100 lingqs:

```json
{
    "count": int,
    "next": string,
    "previous": string,
    "results": [
        List of lingq objects
    ]
}
```

Add ?page={pageNumber} to return a specific page of cards

#### 2. Get single card by primary key

`https://www.lingq.com/api/v3/{languageCode}/cards/{primaryKey}/`

Will return a single lingq object that matches the primaryKey within the language code. If an invalid primaryKey is supplied the api will return a 404 Not found with a return body of

```json
{
    "detail": "Not Found."
}
```

### Patch

#### 1. Update a lingq object

`https://www.lingq.com/api/v2/{languageCode}/cards/{primarykey}/`

Body Json object of the items that will be changing in the lingq object.
Example:

```json
{
    "status": 2
}
```

Note: Not all fields of the object can be updated here. I have tested the following:

1. status (the level, 0-5).
2. tags

### Post

#### 1. Set card reviewed

`https://www.lingq.com/api/v2/{languageCode}/cards/{primaryKey}/review/`

Tells lingq that the card has been reviewed via srs on the date this is sent. Will update lingqs srs_due_date.

It seems like this needs to be called instead of changing the due date manually with the patch request.

Returns an object showing the new srs_due_date and status_changed_date:

```json
{
    "srs_due_date": date,
    "status_changed_date": date
}
```
