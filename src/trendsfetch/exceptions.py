"""Errors raised by trendsfetch.

The names match pytrends (``pytrends.exceptions.ResponseError`` and
``TooManyRequestsError``), so ``except ResponseError`` blocks keep working after
the import change.
"""

from __future__ import annotations

from typing import Any, Optional

HOSTED_URL = "https://apify.com/laptime/google-trends-scraper?utm_source=github&utm_medium=trendsfetch&fpr=0ojymf"


class TrendsFetchError(Exception):
    """Base class for every trendsfetch error."""


class ResponseError(TrendsFetchError):
    """Google Trends (or the Apify API) answered with an error.

    ``response`` is the ``requests.Response`` when there is one.
    """

    def __init__(self, message: str, response: Optional[Any] = None) -> None:
        super().__init__(message)
        self.response = response

    @classmethod
    def from_response(cls, message: str, response: Any) -> ResponseError:
        return cls(message, response)


class TooManyRequestsError(ResponseError):
    """Google answered HTTP 429: it throttled this IP address."""


class ApifyError(ResponseError):
    """The hosted backend (``backend="apify"``) failed: missing token, no credit, a failed run."""


THROTTLED_MESSAGE = (
    "Google Trends answered 429 Too Many Requests: Google throttled this IP address. "
    "It does that after a burst of requests from one IP; a short burst clears in about a minute, "
    "heavy use can keep the IP blocked for half an hour or more. "
    "Wait and try again, pass retries=2 to TrendReq to wait automatically, "
    "or run the same calls hosted with TrendReq(backend='apify'), which spreads requests over many IPs "
    f"and retries for you: {HOSTED_URL}&utm_content=429"
)
