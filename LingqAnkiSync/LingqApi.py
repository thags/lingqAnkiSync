import requests
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import List
from .Models.Lingq import Lingq
from . import Converter


class LingqApi:
    REQUEST_TIMEOUT = 15
    MAX_ATTEMPTS = 3

    def __init__(self, apiKey: str, languageCode: str):
        self.apiKey = apiKey
        self.languageCode = languageCode
        self._baseUrl = f"https://www.lingq.com/api/v3/{languageCode}/cards"
        self.unformattedLingqs = []
        self.lingqs = []
        self.rateLimitCallback = None
        self.skipped_no_hints = 0

    def GetLingqs(self, includeKnowns: bool, progressCallback=None) -> List[Lingq]:
        self.unformattedLingqs = []
        self.lingqs = []
        self.skipped_no_hints = 0
        nextUrl = f"{self._baseUrl}?page=1&page_size=200"
        if not includeKnowns:
            nextUrl += "&status=0&status=1&status=2&status=3"

        while nextUrl is not None:
            wordsResponse = self._GetSinglePage(nextUrl)
            words = wordsResponse.json()["results"]
            self.unformattedLingqs.extend(words)
            page = wordsResponse.json()
            nextUrl = page["next"]
            if progressCallback:
                progressCallback(len(self.unformattedLingqs), page["count"])

        self._ConvertApiToLingqs()
        return self.lingqs

    def WithRetry(self, requestsFunc, **kwargs):
        """Retry temporary HTTP and connection errors, with a finite timeout."""
        kwargs.setdefault("timeout", self.REQUEST_TIMEOUT)
        for attempt in range(self.MAX_ATTEMPTS):
            response = None
            try:
                response = requestsFunc(**kwargs)
                response.raise_for_status()
                return response
            except (requests.Timeout, requests.ConnectionError, requests.HTTPError):
                status = response.status_code if response is not None else None
                retryable = status in (429, 502, 503, 504) or status is None
                if not retryable or attempt == self.MAX_ATTEMPTS - 1:
                    raise
                delay = min(2 ** attempt, 60)
                if status == 429:
                    delay = self._retry_after(response.headers.get("Retry-After"), delay)
                if self.rateLimitCallback:
                    for remaining in range(delay, 0, -1):
                        self.rateLimitCallback(remaining)
                        time.sleep(1)
                else:
                    time.sleep(delay)

    @staticmethod
    def _retry_after(value, fallback):
        try:
            return max(1, min(60, int(value)))
        except (TypeError, ValueError):
            try:
                date = parsedate_to_datetime(value)
                seconds = (date - datetime.now(timezone.utc)).total_seconds()
                return max(1, min(60, int(seconds) + 1))
            except (TypeError, ValueError, OverflowError):
                return fallback

    def _GetSinglePage(self, url):
        headers = {"Authorization": f"Token {self.apiKey}"}
        wordsResponse = self.WithRetry(requests.get, url=url, headers=headers)

        return wordsResponse

    def _ConvertApiToLingqs(self) -> None:
        for lingq in self.unformattedLingqs:
            translations = [hint["text"] for hint in lingq["hints"]]
            popularity = max((hint["popularity"] for hint in lingq["hints"]), default=0)
            if len(translations) > 0:
                self.lingqs.append(
                    Lingq(
                        int(lingq["pk"]),
                        lingq["term"],
                        translations,
                        lingq["status"],
                        lingq["extended_status"],
                        lingq["tags"],
                        lingq["fragment"],
                        lingq["importance"],
                        popularity,
                    )
                )
            else:
                self.skipped_no_hints += 1

    def SyncStatusesToLingq(self, lingqs: List[Lingq], progressCallback=None) -> int:
        successfulUpdates = 0
        totalLingqs = len(lingqs)

        for i, lingq in enumerate(lingqs):
            callback = lambda secondsRemaining: (
                progressCallback(i, totalLingqs, lingq.word, secondsRemaining)
                if progressCallback
                else None
            )
            successfulUpdates += self.SyncOne(lingq, callback, allowDowngrade=True)

            if progressCallback:
                progressCallback(i + 1, totalLingqs, lingq.word)

        return successfulUpdates

    def SyncOne(self, lingq: Lingq, rateLimitCallback=None, allowDowngrade=False):
        """Return True when changed, False when equal, None when LingQ is ahead."""
        self.rateLimitCallback = rateLimitCallback
        try:
            desired = Converter.LingqStatusToLevel(lingq.status, lingq.extendedStatus)
            actual = self._GetLevel(lingq.primaryKey)
            if actual == desired:
                return False
            if not allowDowngrade and Lingq.LEVELS.index(actual) > Lingq.LEVELS.index(desired):
                return None
            headers = {"Authorization": f"Token {self.apiKey}"}
            url = f"{self._baseUrl}/{lingq.primaryKey}/"
            data = {"status": lingq.status, "extended_status": lingq.extendedStatus}
            self.WithRetry(requests.patch, url=url, headers=headers, data=data)
            return True
        finally:
            self.rateLimitCallback = None

    def _GetLevel(self, lingqPk):
        url = f"{self._baseUrl}/{lingqPk}/"
        response = self._GetSinglePage(url)
        status = response.json()["status"]
        extendedStatus = response.json()["extended_status"]

        return Converter.LingqStatusToLevel(status, extendedStatus)

    def _ShouldUpdate(self, lingq) -> bool:
        currentLevel = Converter.LingqStatusToLevel(
            lingq.status, lingq.extendedStatus
        )
        lingqApiLevel = self._GetLevel(lingq.primaryKey)
        return lingqApiLevel != currentLevel
