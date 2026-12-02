"""HTTP access to trends.google.com, the way its own pages load data.

What this relies on (checked against trends.google.com in December 2026):

* ``/trends/api/explore`` needs an ``NID`` cookie. The first call without one is answered
  with HTTP 429 *and* a ``Set-Cookie: NID=...``; the same call with the cookie then works.
  pytrends broke partly because it expected the cookie from the home page.
* Every answer starts with ``)]}'`` (anti-JSON-hijacking prefix) and is JSON after the
  first line.
* Google throttles one IP after a burst of requests (HTTP 429 for about a minute). This
  module paces requests and, when it still happens, either waits (``retries``) or raises
  :class:`~trendsfetch.exceptions.TooManyRequestsError` with a plain explanation. It does
  not rotate IPs or proxies.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple, Union

import requests

from .exceptions import THROTTLED_MESSAGE, ResponseError, TooManyRequestsError

log = logging.getLogger("trendsfetch")

ORIGIN = "https://trends.google.com"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
#: How long a throttled IP is left alone before an automatic retry (seconds).
THROTTLE_WAIT = 60.0

Timeout = Union[float, Tuple[float, float]]


def strip_xssi(body: str) -> str:
    """Removes Google's ``)]}'`` prefix."""
    text = body.lstrip()
    if not text.startswith(")]}"):
        return text
    newline = text.find("\n")
    return text[newline + 1 :] if newline >= 0 else text[5:].lstrip(",")


def parse_json(body: str) -> Any:
    return json.loads(strip_xssi(body))


class GoogleSession:
    """One ``requests.Session`` to trends.google.com with pacing and 429 handling."""

    def __init__(
        self,
        *,
        timeout: Timeout = (2, 5),
        proxies: Union[str, List[str], Dict[str, str], None] = None,
        retries: int = 0,
        backoff_factor: float = 0,
        requests_args: Optional[Mapping[str, Any]] = None,
        min_interval: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )
        self.timeout = timeout
        self.retries = max(0, int(retries or 0))
        self.backoff_factor = float(backoff_factor or 0)
        self.min_interval = max(0.0, float(min_interval))
        self.requests_args: Dict[str, Any] = dict(requests_args or {})
        headers = self.requests_args.pop("headers", None)
        if headers:
            self.session.headers.update(headers)
        self.proxies = _proxy_mapping(proxies)
        self._sleep = sleep
        self._last = 0.0
        self._lock = threading.Lock()
        #: Requests sent, for the curious and for tests.
        self.requests = 0

    def _pace(self) -> None:
        with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                self._sleep(wait)
            self._last = time.monotonic()

    def get(self, url: str, params: Optional[Mapping[str, Any]] = None, *, kind: str = "api") -> requests.Response:
        """GET with pacing; returns a 200 response or raises a trendsfetch error."""
        attempt = 0
        cookie_retry_used = False
        while True:
            self._pace()
            had_nid = "NID" in self.session.cookies
            try:
                self.requests += 1
                res = self.session.get(url, params=params, timeout=self.timeout, proxies=self.proxies, **self.requests_args)
            except requests.RequestException as exc:
                if attempt < self.retries:
                    attempt += 1
                    self._sleep(max(self.backoff_factor * 2 ** (attempt - 1), 1.0))
                    continue
                raise ResponseError(f"Could not reach trends.google.com: {exc}") from exc
            status = res.status_code
            if status == 200:
                return res
            if status == 429:
                # The first explore call without a cookie is answered 429 + Set-Cookie: NID. Retry at once.
                if not cookie_retry_used and not had_nid and "NID" in self.session.cookies:
                    cookie_retry_used = True
                    log.debug("got Google's NID cookie, retrying")
                    continue
                if attempt < self.retries:
                    attempt += 1
                    wait = max(self.backoff_factor * 2 ** (attempt - 1), THROTTLE_WAIT)
                    log.warning("Google Trends throttled this IP (HTTP 429); waiting %.0f s (retry %d of %d)", wait, attempt, self.retries)
                    self._sleep(wait)
                    continue
                raise TooManyRequestsError(THROTTLED_MESSAGE, res)
            if status >= 500 and attempt < self.retries:
                attempt += 1
                self._sleep(max(self.backoff_factor * 2 ** (attempt - 1), 1.0))
                continue
            raise ResponseError(_describe(status, res, kind), res)

    def get_json(self, url: str, params: Optional[Mapping[str, Any]] = None, *, kind: str = "api") -> Any:
        res = self.get(url, params, kind=kind)
        try:
            return parse_json(res.text)
        except ValueError as exc:
            raise ResponseError(f"Google Trends sent something that is not JSON from {url} (did the page change?)", res) from exc


def _describe(status: int, res: requests.Response, kind: str) -> str:
    if status in (400, 401):
        return (
            f"Google Trends rejected the request (HTTP {status}). Check the keywords (at most 5, each under 100 characters), "
            "the timeframe (e.g. 'today 12-m' or '2024-01-01 2024-06-30'; hourly ranges at most 7 days), geo and category."
        )
    if status == 404:
        return f"Google Trends answered 404 Not Found for {res.url.split('?')[0]}" + (
            " (no Trending Now list for this country?)" if kind == "page" else ""
        )
    if status == 403:
        return "Google Trends refused the connection (HTTP 403). This IP or network may be blocked; try another network or backend='apify'."
    return f"Google Trends answered HTTP {status} for {res.url.split('?')[0]}"


def _proxy_mapping(proxies: Union[str, List[str], Dict[str, str], None]) -> Optional[Dict[str, str]]:
    """pytrends took a list of proxies and rotated through them; trendsfetch uses one."""
    if not proxies:
        return None
    if isinstance(proxies, dict):
        return dict(proxies)
    if isinstance(proxies, (list, tuple)):
        if len(proxies) > 1:
            log.warning(
                "trendsfetch does not rotate proxies; using the first of %d. For many IPs use backend='apify'.",
                len(proxies),
            )
        proxy = str(proxies[0])
    else:
        proxy = str(proxies)
    return {"http": proxy, "https": proxy}
